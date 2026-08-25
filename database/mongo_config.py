import os
from pymongo import MongoClient
from dotenv import load_dotenv

# Load environment variables
load_dotenv("hide.env")

# Global singleton client instance
_client = None

def get_db_connection():
    """
    Initializes and returns a pooled, singleton MongoDB database connection.
    Reuses the existing MongoClient instance across application requests.
    """
    global _client
    if _client is None:
        connection_uri = os.environ.get(
            "MONGO_URI",
            "mongodb+srv://Pavankumar:Pavan2005@cluster0.36exf1k.mongodb.net/"
        )
        
        _client = MongoClient(
            connection_uri,
            maxPoolSize=50,
            minPoolSize=5,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000
        )
        
    # Target database name
    return _client['recruitment_copilot']

# Initialize database instance
db = get_db_connection()

# Database collections
candidates_collection = db["candidates"]
jobs_collection = db["jobs"]

# Milestone 4 Performance Optimization: Index Creation
try:
    # Index on candidates for quick filtering, sorting, and status tracking
    candidates_collection.create_index("status")
    candidates_collection.create_index("ats_score")
    candidates_collection.create_index("created_at")
    
    # Unique index on job_id to prevent duplicate postings
    jobs_collection.create_index("job_id", unique=True)
except Exception as e:
    # Gracefully continue if indexes already exist or during offline testing
    pass