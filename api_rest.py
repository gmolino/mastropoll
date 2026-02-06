import asyncio
from src.api.router import app

async def main():
    
    # Lanzar FastAPI
    import uvicorn
    config = uvicorn.Config(app, host="0.0.0.0", port=5050)
    server = uvicorn.Server(config)
    await server.serve()

if __name__ == "__main__":
    asyncio.run(main())