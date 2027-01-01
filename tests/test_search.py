import ddgs as DDGS
from flask import jsonify
from src.services.search_service import BACKEND

query = "example query"
max_results = 5
BACKEND = "yahoo,bing"

results = DDGS().text(query, max_results=max_results, backend=BACKEND)
print(jsonify(results))