# فایل کامل: vector_store_manager.py

from pathlib import Path
from typing import List, Optional
import pandas as pd
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain.schema import Document

from config import CONFIG

class VectorStoreManager:
    """
    کلاسی برای مدیریت کامل چرخه حیات وکتوراستورها برای یک کاربر خاص.
    """

    def __init__(self, user_id: str, embeddings: HuggingFaceEmbeddings, config: dict, verbose: bool = False):
        self.user_id = user_id
        self.embeddings = embeddings
        self.config = config
        self.verbose = verbose

        self.user_datasets_dir = Path(config['DATASETS_DIR']) / user_id
        self.user_vectorstores_dir = Path(config['VECTORSTORES_DIR']) / user_id

        self.user_datasets_dir.mkdir(parents=True, exist_ok=True)
        self.user_vectorstores_dir.mkdir(parents=True, exist_ok=True)

    def _log(self, message: str):
        if self.verbose:
            print(f"[VectorStoreManager][{self.user_id}] {message}")

    def _create_documents_generic(self, df: pd.DataFrame, dataset_name: str) -> List[Document]:
        """
        یک متن کاملاً طبیعی و پاراگرافی از هر ردیف می‌سازد.
        """
        documents = []
        for _, row in df.iterrows():
            title_col = next((col for col in df.columns if 'name' in col.lower() or 'title' in col.lower()), None)
            
            if title_col and pd.notna(row[title_col]):
                title_text = f"این اطلاعات در مورد '{row[title_col]}' است. "
            else:
                title_text = "اطلاعات به شرح زیر است: "
            
            content_parts = []
            for col in df.columns:
                if col == title_col:
                    continue
                
                val = row[col]
                if pd.notna(val) and str(val).strip() != '':
                    clean_col_name = str(col).replace('_', ' ').strip()
                    content_parts.append(f"{clean_col_name} آن عبارت است از: {str(val)}.")
            
            full_content = title_text + " ".join(content_parts)
            
            metadata = {'dataset': dataset_name, 'user_id': self.user_id}
            if title_col and pd.notna(row[title_col]):
                metadata['title'] = str(row[title_col])

            documents.append(Document(page_content=full_content, metadata=metadata))
        return documents

    def build_vectorstores_for_user(self, overwrite: bool = False, pattern: str = "*.csv", recursive: bool = False) -> List[str]:
        """
        برای هر فایل CSV در پوشه دیتاست کاربر، یک وکتوراستور می‌سازد.
        """
        self._log(f"Scanning for datasets in: {self.user_datasets_dir.resolve()}")
        built: List[str] = []
        file_iter = self.user_datasets_dir.rglob(pattern) if recursive else self.user_datasets_dir.glob(pattern)

        for csv_path in sorted(file_iter):
            if not csv_path.is_file() or csv_path.suffix.lower() != ".csv": continue
            dataset_name = csv_path.stem
            vs_dir = self.user_vectorstores_dir / f"{dataset_name}_database"
            
            if not overwrite and (vs_dir / "index.faiss").exists():
                self._log(f"Skipping '{dataset_name}' (already exists).")
                continue

            self._log(f"Building vectorstore for '{dataset_name}'...")
            try:
                df = pd.read_csv(csv_path)
                documents = self._create_documents_generic(df, dataset_name=dataset_name)
                if not documents:
                    self._log(f"No documents created from '{csv_path.name}'. Skipping.")
                    continue

                vectorstore = FAISS.from_documents(documents, self.embeddings)
                vs_dir.mkdir(parents=True, exist_ok=True)
                vectorstore.save_local(str(vs_dir))
                self._log(f"Saved vectorstore: {vs_dir}")
                built.append(dataset_name)
            except Exception as e:
                self._log(f"Failed to build for '{csv_path.name}': {e}")
        
        if not built and any(self.user_datasets_dir.glob(pattern)):
             self._log("All vectorstores are up to date.")
        return built

    def list_available_vectorstores(self) -> List[str]:
        """
        لیست نام دیتاست‌هایی که وکتوراستور آماده دارند را برمی‌گرداند.
        """
        names = []
        for p in sorted(self.user_vectorstores_dir.glob("*_database")):
            if (p / "index.faiss").exists():
                names.append(p.name.replace("_database", ""))
        return names

    def get_vectorstore(self, dataset_name: str) -> Optional[FAISS]:
        """
        یک وکتوراستور خاص را بر اساس نام دیتاست بارگذاری کرده و برمی‌گرداند.
        """
        vs_dir = self.user_vectorstores_dir / f"{dataset_name}_database"
        if not (vs_dir / "index.faiss").exists():
            self._log(f"Vectorstore for '{dataset_name}' not found at {vs_dir}")
            return None
        self._log(f"Loading vectorstore for '{dataset_name}'...")
        try:
            return FAISS.load_local(
                str(vs_dir), self.embeddings, allow_dangerous_deserialization=True
            )
        except Exception as e:
            self._log(f"Error loading vectorstore '{dataset_name}': {e}")
            return None

    def find_new_datasets(self, pattern: str = "*.csv", recursive: bool = False) -> List[str]:
        """
        فقط نام دیتاست‌هایی را پیدا می‌کند که فایل CSV دارند اما وکتوراستور آماده ندارند.
        """
        new_datasets = []
        file_iter = self.user_datasets_dir.rglob(pattern) if recursive else self.user_datasets_dir.glob(pattern)
        
        for csv_path in sorted(file_iter):
            if not csv_path.is_file() or csv_path.suffix.lower() != ".csv": continue
            dataset_name = csv_path.stem
            vs_dir = self.user_vectorstores_dir / f"{dataset_name}_database"
            if not (vs_dir / "index.faiss").exists():
                new_datasets.append(dataset_name)
        return new_datasets


    def append_csv_row(self, dataset_name: str, row: dict) -> bool:
        """
        Append a new row to the CSV dataset.
        Dedupe by checking if 'url' exists.
        """
        csv_path = self.user_datasets_dir / f"{dataset_name}.csv"
        try:
            if csv_path.exists():
                df = pd.read_csv(csv_path)
                if 'url' in df.columns and row.get('url') in df['url'].values:
                    self._log(f"Row with url {row['url']} already exists in {dataset_name}.csv")
                    return False
            else:
                df = pd.DataFrame(columns=list(row.keys()))

            new_df = pd.DataFrame([row])
            df = pd.concat([df, new_df], ignore_index=True)
            df.to_csv(csv_path, index=False, encoding='utf-8')
            self._log(f"Appended row to {dataset_name}.csv")
            return True
        except Exception as e:
            self._log(f"CSV append failed for {dataset_name}: {e}")
            return False


    def append_documents(self, dataset_name: str, documents: List[Document]) -> bool:
        """
        Append documents to existing or new vectorstore without rebuild.
        """
        vs_dir = self.user_vectorstores_dir / f"{dataset_name}_database"
        try:
            if (vs_dir / "index.faiss").exists():
                vectorstore = self.get_vectorstore(dataset_name)
                if vectorstore is None:
                    raise ValueError("Failed to load existing vectorstore")
                vectorstore.add_documents(documents)
            else:
                vectorstore = FAISS.from_documents(documents, self.embeddings)
                vs_dir.mkdir(parents=True, exist_ok=True)
            vectorstore.save_local(str(vs_dir))
            self._log(f"Appended {len(documents)} documents to {dataset_name} vectorstore")
            return True
        except Exception as e:
            self._log(f"Vectorstore append failed for {dataset_name}: {e}")
            return False


def build_for_all_users(overwrite: bool = False):
    """
    یک ابزار مدیریتی برای ساخت/به‌روزرسانی وکتوراستورهای تمام کاربران.
    """
    from rag_system import RAGSystem
    print("\n" + "="*70)
    print("🏗️  Build VectorStores for ALL Users - Utility")
    print("="*70)
    if overwrite: print("\n⚠️  Overwrite mode enabled. Existing vectorstores will be rebuilt.")
    else: print("\n🔄  Update mode enabled. Only new datasets will be built.")

    datasets_base_dir = Path(CONFIG.get('DATASETS_DIR'))
    if not datasets_base_dir.exists():
        print(f"❌ Base datasets directory not found: {datasets_base_dir}")
        return

    user_dirs = [d for d in datasets_base_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
    if not user_dirs:
        print("🤷 No user directories found to build from.")
        return

    print(f"🔍 Found {len(user_dirs)} user(s): {[d.name for d in user_dirs]}")
    total_built_count = 0
    for user_dir in user_dirs:
        user_id = user_dir.name
        print("\n" + "─"*50)
        print(f"Processing user: '{user_id}'")
        print("─"*50)
        try:
            builder_rag = RAGSystem(verbose=True, user_id=user_id)
            built_list = builder_rag.build_user_vectorstores(overwrite=overwrite)
            if built_list:
                print(f"✓ Successfully built for '{user_id}': {', '.join(built_list)}")
                total_built_count += len(built_list)
            else:
                print(f"✓ Vectorstores for '{user_id}' are up-to-date or no new CSVs found.")
        except Exception as e:
            import traceback
            print(f"❌ An error occurred while building for user '{user_id}': {e}")
            traceback.print_exc()
    print("\n" + "="*70)
    print(f"✅ Build process finished. Total new/overwritten vectorstores: {total_built_count}")
    print("="*70 + "\n")
