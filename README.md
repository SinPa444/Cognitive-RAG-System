# 🧠 Cognitive RAG System: Multi-User with Long-Term Memory & RSS

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python)
![LangChain](https://img.shields.io/badge/LangChain-v0.2-green?style=for-the-badge&logo=chainlink)
![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-orange?style=for-the-badge)
![FAISS](https://img.shields.io/badge/Vector%20DB-FAISS-yellow?style=for-the-badge)

> **A production-grade, modular Retrieval-Augmented Generation (RAG) system designed for persistent context, autonomous learning via RSS, and multi-user isolation.**

This project goes beyond simple RAG scripts by implementing a **human-like memory architecture**. It distinguishes between short-term conversation context and long-term important facts, storing them permanently. It is fully optimized for local execution using **Ollama** (supporting models like Dorna and Llama 3).

---

## ✨ Key Features

### 🧠 Dual-Layer Memory Architecture
Unlike standard chat history, this system features a sophisticated memory manager:
*   **Short-Term Memory (RAM):** Keeps the immediate context of the last ~10 interactions.
*   **Long-Term Memory (Vectorized):** Automatically detects "important" interactions (filtering out trivial "Hello/Goodbye" chats) and saves them into a permanent FAISS vector store. The RAG engine retrieves *past* conversations alongside documents to answer questions.

### 📰 Autonomous RSS Ingestion
*   **Live Monitoring:** Monitors configured RSS feeds (e.g., Tech News) in the background using `APScheduler`.
*   **Full Content Extraction:** Uses `newspaper3k` to visit the URLs, extract the full article text (not just the summary), and append it to the Vector Store in real-time.

### 🏗️ Dynamic & Multi-User
*   **User Isolation:** Data, vector stores, and memories are sandboxed per `user_id`.
*   **Auto-Build:** Simply drop `.csv` datasets into a user's folder, and the system detects and builds/updates the vector indexes automatically.

### 🤖 Local & Private
*   **No API Keys:** Built to run on your own hardware using **Ollama**.
*   **Persian & English:** Optimized configurations for **Dorna** (LLM) and **Tooka** (Embeddings).

---

## 📂 Code Structure & Logic

Here is a deep dive into how the source code modules interact:

| File | Description |
| :--- | :--- |
| **`rag_system.py`** | **The Orchestrator.** It initializes the LLM and Embeddings. It contains the core **LCEL (LangChain Expression Language)** chain that intelligently decides priority between "Document Context", "Conversation History", and the "User Question". |
| **`memory_manager.py`** | **The Hippocampus.** Manages the storage logic. It includes the algorithm to decide *if* a conversation is worth saving to long-term storage (filtering trivial chit-chat). It merges retrieved memories with the current context. |
| **`vector_store_manager.py`** | **The Librarian.** Handles the ETL pipeline. It reads CSVs, converts rows into rich narrative text Documents, and manages the FAISS indexes on the disk. |
| **`rss_ingestor.py`** | **The Scout.** Connects to the internet. It parses RSS feeds, deduplicates articles by URL, fetches full text, and pushes updates to the `VectorStoreManager`. |
| **`interactive_session.py`** | **The Interface.** Handles the CLI user experience, including switching datasets, viewing memory stats, and running the chat loop. |
| **`config.py`** | **The Controls.** Central configuration for paths, model names, and hyperparameters (Temperature, Top_K, etc.). |

---

## 🛠️ Installation

### 1. Prerequisites
*   Python 3.10+
*   [Ollama](https://ollama.com/) installed and running.
*   A CUDA-enabled GPU is recommended for faster embedding/inference.

### 2. Clone & Install
```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
cd YOUR_REPO_NAME

# Install dependencies
pip install langchain langchain-community langchain-huggingface langchain-ollama faiss-gpu pandas feedparser newspaper3k apscheduler
