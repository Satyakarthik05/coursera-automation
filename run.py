import uvicorn

from app.config import HOST, PORT

if __name__ == "__main__":
    print(f"Coursera Automation Studio running at http://{HOST}:{PORT} (auto-reload enabled)")
    uvicorn.run(
        "app.main:app",
        host=HOST,
        port=PORT,
        reload=True,
        reload_dirs=["app", "frontend"],
    )
