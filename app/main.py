import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.database import connect_to_mongo, close_mongo_connection
from app.api import auth, documents, ai, reports, admin

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Connect to MongoDB
    await connect_to_mongo()
    yield
    # Shutdown: Close MongoDB connection
    await close_mongo_connection()

app = FastAPI(
    title=settings.APP_NAME,
    description="Enterprise AI SaaS Platform with MongoDB, PyMuPDF, OpenAI/Groq, and React 19.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    redirect_slashes=False,
    lifespan=lifespan
)

# CORS Middleware Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Static Files (Uploads & Reports)
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.REPORT_DIR, exist_ok=True)

app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
app.mount("/reports_static", StaticFiles(directory=settings.REPORT_DIR), name="reports_static")

# Register API Routers with both /api/v1 and top-level prefixes
api_v1_prefix = "/api/v1"
app.include_router(auth.router, prefix=api_v1_prefix)
app.include_router(documents.router, prefix=api_v1_prefix)
app.include_router(ai.router, prefix=api_v1_prefix)
app.include_router(reports.router, prefix=api_v1_prefix)
app.include_router(admin.router, prefix=api_v1_prefix)

# Top-level fallback mounts for legacy/direct client calls
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(ai.router)
app.include_router(reports.router)
app.include_router(admin.router)

@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "database": "MongoDB",
        "status": "healthy",
        "version": "1.0.0",
        "docs": "/docs"
    }
