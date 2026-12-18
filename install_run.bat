powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -StartQdrant
 docker run -d --name jr-ai-rag-qdrant -p 6333:6333 -p 6334:6334 -v jr-ai-rag-qdrant:/qdrant/storage qdrant/qdrant