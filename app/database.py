import asyncio
from typing import Dict, Any, List, Optional
from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings

class InMemoryCursor:
    def __init__(self, data: List[Dict[str, Any]]):
        self._data = data
        self._sort_key = None
        self._sort_dir = 1

    def sort(self, key: str, direction: int = 1):
        self._sort_key = key
        self._sort_dir = direction
        return self

    def limit(self, count: int):
        self._data = self._data[:count]
        return self

    async def to_list(self, length: Optional[int] = None) -> List[Dict[str, Any]]:
        result = list(self._data)
        if self._sort_key:
            reverse = (self._sort_dir == -1)
            result.sort(key=lambda x: x.get(self._sort_key, ""), reverse=reverse)
        if length is not None:
            result = result[:length]
        return result

class InMemoryCollection:
    def __init__(self, name: str):
        self.name = name
        self.store: List[Dict[str, Any]] = []

    async def create_index(self, key: str, unique: bool = False):
        pass

    async def find_one(self, query: Dict[str, Any], sort: Optional[List] = None) -> Optional[Dict[str, Any]]:
        matches = self._filter(query)
        if sort and matches:
            sort_key, direction = sort[0]
            matches.sort(key=lambda x: x.get(sort_key, ""), reverse=(direction == -1))
        return matches[0] if matches else None

    def find(self, query: Dict[str, Any]) -> InMemoryCursor:
        matches = self._filter(query)
        return InMemoryCursor(matches)

    async def insert_one(self, doc: Dict[str, Any]):
        self.store.append(dict(doc))
        return doc

    async def update_one(self, query: Dict[str, Any], update: Dict[str, Any]):
        matches = self._filter(query)
        if matches:
            target = matches[0]
            if "$set" in update:
                target.update(update["$set"])

    async def delete_one(self, query: Dict[str, Any]):
        matches = self._filter(query)
        if matches:
            self.store.remove(matches[0])

    async def delete_many(self, query: Dict[str, Any]):
        to_remove = self._filter(query)
        for doc in to_remove:
            if doc in self.store:
                self.store.remove(doc)

    async def count_documents(self, query: Dict[str, Any]) -> int:
        return len(self._filter(query))

    def _filter(self, query: Dict[str, Any]) -> List[Dict[str, Any]]:
        results = []
        for doc in self.store:
            match = True
            for k, v in query.items():
                if k == "$in":
                    continue
                if isinstance(v, dict):
                    if "$regex" in v:
                        import re
                        pattern = v["$regex"]
                        flags = re.IGNORECASE if v.get("$options") == "i" else 0
                        if not re.search(pattern, str(doc.get(k, "")), flags):
                            match = False
                            break
                    if "$in" in v:
                        if doc.get(k) not in v["$in"]:
                            match = False
                            break
                elif doc.get(k) != v:
                    match = False
                    break
            if match:
                results.append(doc)
        return results

class InMemoryDatabase:
    def __init__(self):
        self.collections: Dict[str, InMemoryCollection] = {}

    def __getattr__(self, name: str) -> InMemoryCollection:
        if name not in self.collections:
            self.collections[name] = InMemoryCollection(name)
        return self.collections[name]

    def __getitem__(self, name: str) -> InMemoryCollection:
        return getattr(self, name)

class MongoDBManager:
    client: Optional[AsyncIOMotorClient] = None
    db = None
    is_fallback: bool = False

db_container = MongoDBManager()

async def connect_to_mongo():
    try:
        # Try real Motor client with 1.5 sec connection timeout
        client = AsyncIOMotorClient(settings.MONGODB_URL, serverSelectionTimeoutMS=1500)
        # Test connection ping
        await client.admin.command('ping')
        
        db_container.client = client
        db_container.db = client[settings.MONGODB_DB_NAME]
        db_container.is_fallback = False
        print(f"Connected to MongoDB at {settings.MONGODB_URL} (Database: {settings.MONGODB_DB_NAME})")

        # Create indexes
        await db_container.db.users.create_index("email", unique=True)
        await db_container.db.documents.create_index("user_id")
        await db_container.db.pages.create_index("document_id")
        await db_container.db.ai_results.create_index("page_id")

    except Exception as e:
        print(f"Local MongoDB server not reachable ({e}). Activating MongoDB Memory Storage Engine...")
        db_container.db = InMemoryDatabase()
        db_container.is_fallback = True

async def close_mongo_connection():
    if db_container.client:
        db_container.client.close()
        print("MongoDB connection closed.")

def get_database():
    return db_container.db
