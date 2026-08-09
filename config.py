CONFIG = {
    'DATASETS_DIR': '/home/sina/Desktop/sr2/dataset',
    'VECTORSTORES_DIR': '/home/sina/Desktop/sr2/vectorstores',
    # 'DATASET_PATH': '/home/npc/Documents/Fine-tune-LLM/dataset/rag/book.csv',
    # 'VECTORSTORE_PATH': '/home/npc/Documents/Fine-tune-LLM/database/faiss_books',
    'EMBEDDING_MODEL': '/home/sina/Desktop/Sina/AI/Models/Sentence-Embedding/Tooka-SBERT',
    'MEMORY_DIR': '/home/sina/Desktop/sr2/memories',

    'LLM_MODEL': 'dorna2',
    'OLLAMA_BASE_URL': 'http://localhost:11434',
    
    'USE_GPU': True,
    'EMBEDDING_BATCH_SIZE': 128,
    'NORMALIZE_EMBEDDINGS': True,
    
    'SEARCH_TYPE': 'similarity',
    'TOP_K_RESULTS': 2,
    'FETCH_K': 20,
    'LAMBDA_MULT': 0.7,
    
    'TEMPERATURE': 0.1,
    'NUM_CTX': 4096,
    'NUM_PREDICT': 750,
    'REPEAT_PENALTY': 1.3,
    'TOP_K': 20,
    'TOP_P': 0.7,
    
    'FORCE_RECREATE': False,
    'SHOW_SOURCES': True,

    'SHORT_TERM_MEMORY_SIZE': 10,
    'ENABLE_MEMORY': True,

    'RSS_ENABLED': True,
    'RSS_SITES': [
        {
            'name': 'zoomit',
            'feed_url': 'https://www.zoomit.ir/feed/',
            'dataset_name': 'zoomit',
            'interval_minutes': 10,
            'columns': ['title', 'content', 'pub_date', 'url']
        }
    ],
}
