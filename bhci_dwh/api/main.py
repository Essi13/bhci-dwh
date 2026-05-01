"""
main.py — API FastAPI BHCI
Déployer sur Render.com (gratuit)
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from nl2sql import interroger
import logging

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="BHCI Data Warehouse API",
    description="Interrogez le Data Warehouse BHCI en langage naturel",
    version="1.0.0"
)

# Autoriser les requêtes depuis Streamlit Cloud
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class QuestionRequest(BaseModel):
    question: str

class QuestionResponse(BaseModel):
    success:   bool
    question:  str
    sql:       str | None
    colonnes:  list | None = None
    donnees:   list
    nb_lignes: int = 0
    erreur:    str | None = None

@app.get("/")
def accueil():
    return {"message": "API BHCI DWH — opérationnelle", "docs": "/docs"}

@app.post("/query", response_model=QuestionResponse)
def query(req: QuestionRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="La question ne peut pas être vide.")
    resultat = interroger(req.question)
    return resultat

@app.get("/health")
def health():
    return {"status": "ok"}
