# فایل: rag_system.py (نسخه نهایی با رویکرد یکپارچه و توکن توقف)

from typing import Dict, Any, Optional
import torch
import shutil

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_ollama import OllamaLLM
from langchain.prompts import PromptTemplate
from langchain_core.runnables import RunnablePassthrough, RunnableParallel, RunnableLambda
from langchain_core.output_parsers import StrOutputParser

from config import CONFIG
from memory_manager import MemoryManager
from vector_store_manager import VectorStoreManager
from rss_ingestor import RSSIngestor

class RAGSystem:
    """
    کلاس ارکستراتور اصلی سیستم RAG با استفاده از یک زنجیره LCEL یکپارچه.
    """

    def __init__(self, config: Optional[Dict] = None, user_id: str = "default", verbose: bool = False):
        self.config = config or CONFIG
        self.user_id = user_id
        self.verbose = verbose
        self.enable_memory = self.config.get('ENABLE_MEMORY', True)

        self.device = self._setup_device()
        self.embeddings = self._load_embeddings()
        self.llm = self._load_llm()

        self.memory_manager = MemoryManager(
            user_id=self.user_id,
            embeddings=self.embeddings,
            config=self.config,
            verbose=self.verbose
        )
        self.vstore_manager = VectorStoreManager(
            user_id=self.user_id,
            embeddings=self.embeddings,
            config=self.config,
            verbose=self.verbose
        )

        if self.config.get('RSS_ENABLED', False):
            self.rss_ingestor = RSSIngestor(
                user_id=self.user_id,
                embeddings=self.embeddings,
                config=self.config,
                vstore_manager=self.vstore_manager,
                verbose=self.verbose
            )
            self._log("RSS ingestor initialized.")

        self.qa_chain = None
        self.current_dataset = None
        
        self._log("System initialized. No dataset is active.")

    def _log(self, message: str):
        if self.verbose:
            print(f"[RAGSystem][{self.user_id}] {message}")

    def _setup_device(self) -> str:
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        self._log(f"Using device: {device}")
        return device

    def _load_embeddings(self) -> HuggingFaceEmbeddings:
        self._log("Loading embedding model...")
        return HuggingFaceEmbeddings(
            model_name=self.config['EMBEDDING_MODEL'],
            model_kwargs={'device': self.device},
            encode_kwargs={
                'batch_size': self.config['EMBEDDING_BATCH_SIZE'],
                'normalize_embeddings': self.config['NORMALIZE_EMBEDDINGS'],
            },
            show_progress=False
        )

    def _load_llm(self) -> OllamaLLM:
        self._log("Loading LLM...")
        return OllamaLLM(
            model=self.config['LLM_MODEL'],
            base_url=self.config['OLLAMA_BASE_URL'],
            temperature=self.config['TEMPERATURE'],
            num_predict=self.config['NUM_PREDICT'],
            repeat_penalty=self.config['REPEAT_PENALTY'],
            top_k=self.config['TOP_K'],
            top_p=self.config['TOP_P'],
            stop=["[END]", "سوال کاربر:", "---"]
        )

    def _create_qa_chain(self, vectorstore):
        """
        ایجاد QA Chain یکپارچه با استفاده از LCEL که حافظه و RAG را با هم مدیریت می‌کند.
        """
        retriever = vectorstore.as_retriever(
            search_type=self.config['SEARCH_TYPE'],
            search_kwargs={"k": self.config.get('TOP_K_RESULTS', 2)}
        )
        
        # پرامپت هوشمند که به مدل یاد می‌دهد چگونه با منابع مختلف کار کند
        prompt = PromptTemplate(
            template="""شما یک دستیار هوشمند هستید که با دقت به سوالات پاسخ می‌دهید. شما دو منبع اطلاعاتی دارید: "زمینه اصلی" و "تاریخچه مکالمه".

**[[[قوانین مطلق]]]**
1.  **اولویت با "زمینه اصلی" است:** پاسخ شما باید **همیشه** بر اساس اطلاعات "زمینه اصلی" (Context) باشد.
2.  **استفاده هوشمند از تاریخچه:** فقط اگر سوال فعلی به طور واضح به مکالمه قبل ارجاع می‌دهد (مانند "قیمتش چقدر بود؟")، از "تاریخچه مکالمه" برای فهم منظور سوال استفاده کن. اگر سوال یک موضوع جدید است، تاریخچه را نادیده بگیر.
3.  **پاسخ مستقیم:** اطلاعات را به صورت یک پاراگراف یا لیست خوانا و منسجم ارائه بده.
4.  **صداقت:** اگر پاسخ در "زمینه اصلی" وجود ندارد، فقط بنویس: "اطلاعات مورد نظر در دیتاست موجود نیست."
5.  **پایان پاسخ:** پاسخ خود را با توکن `[END]` به پایان برسان.

---
**۱. زمینه اصلی (بالاترین اولویت):**
{context}
---
**۲. تاریخچه مکالمه (برای فهم سوالات وابسته):**
{memory_context}
---
**سوال فعلی کاربر:**
{question}
---
**پاسخ:**
""",
            input_variables=["context", "memory_context", "question"]
        )

        output_parser = StrOutputParser()

        def format_docs(docs):
            return "\n\n".join(doc.page_content for doc in docs)

        def get_memory_context(input_dict):
            question = input_dict.get("question", "")
            if self.enable_memory and self.memory_manager:
                context, _ = self.memory_manager.get_context_from_memory(question, k=2)
                return context or "هیچ مکالمه مرتبطی در تاریخچه پیدا نشد."
            return "حافظه غیرفعال است."

        # زنجیره LCEL یکپارچه
        setup_and_retrieval = RunnableParallel(
            # ورودی اصلی (سوال) را به همه جا پاس می‌دهیم
            question=RunnablePassthrough(),
            # حافظه را بر اساس سوال استخراج می‌کنیم
            memory_context=RunnableLambda(lambda q: get_memory_context({"question": q})),
            # زمینه RAG را بر اساس سوال استخراج می‌کنیم
            context=RunnablePassthrough() | retriever | format_docs
        )

        rag_chain = setup_and_retrieval | prompt | self.llm | output_parser
        
        return rag_chain

    def switch_dataset(self, dataset_name: str) -> bool:
        """جابجایی به یک دیتاست جدید و بازسازی زنجیره QA."""
        vectorstore = self.vstore_manager.get_vectorstore(dataset_name)
        if vectorstore:
            self.qa_chain = self._create_qa_chain(vectorstore)
            self.current_dataset = dataset_name
            self._log(f"Successfully switched to dataset: '{dataset_name}'")
            return True
        else:
            self._log(f"Failed to switch to dataset: '{dataset_name}'")
            self.qa_chain = None
            self.current_dataset = None
            return False

    def query(self, question: str) -> Dict[str, Any]:
        """
        اجرای پرس‌وجو با مدیریت هوشمند حالت‌های RAG و Non-RAG.
        """
        # مدیریت سوالات عمومی
        if question.strip().lower() in ['سلام', 'hello', 'hi', 'درود']:
            answer = 'سلام! چطور می‌تونم کمکتون کنم؟'
            if self.enable_memory: self.memory_manager.add_interaction(question, answer)
            return {'answer': answer}

        # ✅✅✅ تغییر اصلی اینجاست ✅✅✅
        # بررسی اینکه آیا در حالت RAG هستیم یا Non-RAG
        if self.qa_chain:
            # --- حالت RAG (یک دیتاست فعال است) ---
            self._log("Querying with RAG chain...")
            raw_answer = self.qa_chain.invoke(question)
        else:
            # --- حالت Non-RAG (فقط مکالمه با حافظه) ---
            self._log("Querying in conversation-only mode...")
            # فقط از حافظه برای پاسخگویی استفاده کن
            if self.enable_memory:
                memory_context, _ = self.memory_manager.get_context_from_memory(question, k=5)
                if not memory_context:
                    memory_context = "هیچ تاریخچه‌ای وجود ندارد."
                
                conversation_prompt = PromptTemplate(
                    template="""شما یک دستیار مکالمه هستید. بر اساس "تاریخچه مکالمه" (در صورت وجود) به "سوال فعلی" پاسخ دهید.
    ---
    تاریخچه مکالمه:
    {history}
    ---
    سوال فعلی: {question}
    ---
    پاسخ:""",
                    input_variables=["history", "question"]
                )
                conversation_chain = conversation_prompt | self.llm | StrOutputParser()
                raw_answer = conversation_chain.invoke({"history": memory_context, "question": question})
            else:
                # اگر حافظه هم غیرفعال باشد، مستقیما با LLM صحبت کن
                raw_answer = self.llm.invoke(question)

        # تمیزکاری و ذخیره در حافظه
        clean_answer = raw_answer.replace("[END]", "").strip()
        if self.enable_memory:
            self.memory_manager.add_interaction(question, clean_answer)

        return {'answer': clean_answer}

    # --- توابع مدیریتی (بدون تغییر) ---
    def build_user_vectorstores(self, **kwargs):
        return self.vstore_manager.build_vectorstores_for_user(**kwargs)

    def list_available_datasets(self):
        return self.vstore_manager.list_available_vectorstores()
        
    def clear_user_memory(self, **kwargs):
        if self.memory_manager:
            self.memory_manager.clear_memory(**kwargs)

    def get_memory_stats(self):
        return self.memory_manager.get_statistics() if self.memory_manager else {}

    def rss_ingest_once(self) -> int:
        """Perform one RSS ingest cycle."""
        if hasattr(self, 'rss_ingestor'):
            return self.rss_ingestor.ingest_once()
        self._log("RSS not enabled.")
        return 0
