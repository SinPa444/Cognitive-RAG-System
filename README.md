<div align="center">

# 🧠 Cognitive RAG System
### Memory-Augmented AI Assistant with RSS Intelligence

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-v0.2-1C3C3C?style=for-the-badge&logo=chainlink&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-Local_LLM-000000?style=for-the-badge&logo=ollama&logoColor=white)
![FAISS](https://img.shields.io/badge/Vector_DB-FAISS-F2C811?style=for-the-badge&logoColor=black)

**A production-grade Retrieval-Augmented Generation (RAG) system designed for persistent context, autonomous learning, and multi-user isolation.**

[Features](#-key-features) • [Architecture](#-system-architecture) • [Installation](#-installation-waiter) • [Models & Credits](#-powered-by--credits)

</div>

---

## 📖 Overview

This project is not just another RAG script. It is a **Cognitive Architecture** that mimics human memory retention. While standard LLMs forget context after the window closes, this system distinguishes between:
1.  **Short-Term Context:** Immediate conversation flow (RAM).
2.  **Long-Term Memory:** Important facts and Q&A interactions stored permanently in a Vector Database.

Optimized for **Persian (Farsi)** and English, running locally with **Ollama** (Dorna/Llama3) to ensure privacy and zero API costs.

---

## ✨ Key Features

### 🧠 Dual-Layer Memory Manager
*   **Short-Term (RAM):** Uses a `deque` buffer to maintain the immediate thread of conversation (last ~10 turns).
*   **Long-Term (Vectorized):** Automatically analyzes interactions. If a conversation contains valuable information (non-trivial), it is embedded and saved to **FAISS**.
*   **Smart Retrieval:** When you ask a question, the system queries *both* your uploaded documents AND your past memories to construct an answer.

### 📰 Autonomous RSS Ingestor
*   **Live Monitoring:** A background scheduler (`APScheduler`) watches defined RSS feeds (e.g., Tech News, Blogs).
*   **Full-Text Extraction:** Uses `newspaper3k` to crawl the actual article URLs (not just RSS summaries), cleans the text, and updates the Knowledge Base in real-time.
*   **Deduplication:** Ensures no duplicate articles are added to the vector store.

### 🏗️ Dynamic Multi-User Environment
*   **Sandboxed User Spaces:** Data, memories, and vector stores are isolated per `user_id`.
*   **Auto-Build Pipeline:** Simply drop `.csv` files into a user folder. The system detects new datasets and builds the FAISS indexes automatically upon login.

---

## 🧩 System Architecture

The codebase is modular and decoupled for scalability:

| Module | Functionality |
| :--- | :--- |
| `rag_system.py` | **The Brain.** Orchestrates the LCEL chains and merges context from Documents and Memory. |
| `memory_manager.py` | **The Hippocampus.** Decides what to remember and what to forget. Handles storage logic. |
| `rss_ingestor.py` | **The Scout.** Fetches external knowledge from the web and vectorizes it. |
| `vector_store_manager.py` | **The Librarian.** Handles ETL (Extract, Transform, Load) for documents. |
| `interactive_session.py` | **The Interface.** A rich CLI for managing datasets and chatting. |
| **`config.py`** | **The Controls.** Central configuration for paths, model names, and hyperparameters (Temperature, Top_K, etc.). |

---

## ⚡ Powered By & Credits

This project stands on the shoulders of giants. We utilize state-of-the-art open-source models, specifically optimized for Persian/English capability.

| Component | Tool / Model | Description & Link |
| :--- | :--- | :--- |
| **LLM Runtime** | **Ollama** | Runs the large language models locally. [Visit Ollama](https://ollama.com/) |
| **LLM Model** | **Dorna v2** | A powerful Persian-English LLM by **PartAI**. [HuggingFace Link](https://huggingface.co/PartAI/Dorna-Llama3-8B-Instruct) |
| **Embeddings** | **Tooka SBERT** | Sentence Embeddings optimized for semantic search in Persian. [HuggingFace Link](https://huggingface.co/PartAI/Tooka-SBERT-V2-Small) |
| **Vector DB** | **FAISS** | Facebook AI Similarity Search for dense vector clustering. [GitHub Link](https://github.com/facebookresearch/faiss) |
| **Orchestrator** | **LangChain** | The framework for chaining LLM components. [Documentation](https://python.langchain.com/docs/get_started/introduction) |

---

## 🛠️ Installation & Setup

### 1. System Requirements
*   Python 3.10+
*   **Ollama** installed and running in the background.
*   (Optional) NVIDIA GPU for faster embedding/inference.

### 2. Clone Repository
```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
cd YOUR_REPO_NAME
