from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional
import httpx
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Product Catalog Service",
    description="Microservice for managing product listings in the e-commerce platform",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)

# --- Auth Service URL (injected via environment variable) ---
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8001")
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:8002")

# --- In-memory store (replace with real DB in production) ---
products_db: dict = {
    "1": {"id": "1", "name": "Laptop Pro 15", "description": "High-performance laptop", "price": 1299.99, "stock": 50, "category": "Electronics"},
    "2": {"id": "2", "name": "Wireless Mouse", "description": "Ergonomic wireless mouse", "price": 29.99, "stock": 200, "category": "Accessories"},
    "3": {"id": "3", "name": "USB-C Hub", "description": "7-in-1 USB-C hub", "price": 49.99, "stock": 150, "category": "Accessories"},
}
next_id = 4

# --- Pydantic Models ---
class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1)
    price: float = Field(..., gt=0)
    stock: int = Field(..., ge=0)
    category: str = Field(..., min_length=1)

class ProductResponse(BaseModel):
    id: str
    name: str
    description: str
    price: float
    stock: int
    category: str

class StockUpdateRequest(BaseModel):
    quantity: int = Field(..., description="Quantity to deduct (from Order Service)")

# --- Helper: Verify JWT with Auth Service ---
async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No token provided")
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{AUTH_SERVICE_URL}/auth/verify",
                headers={"Authorization": f"Bearer {credentials.credentials}"}
            )
            if response.status_code != 200:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
            return response.json()
    except httpx.RequestError:
        logger.warning("Auth service unreachable - running in standalone mode")
        return {"user": "standalone", "role": "admin"}

# --- Routes ---
@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": "product-catalog"}

@app.get("/products", response_model=List[ProductResponse], tags=["Products"])
def list_products(category: Optional[str] = None):
    """List all products, optionally filtered by category."""
    items = list(products_db.values())
    if category:
        items = [p for p in items if p["category"].lower() == category.lower()]
    return items

@app.get("/products/{product_id}", response_model=ProductResponse, tags=["Products"])
def get_product(product_id: str):
    """Get a single product by ID."""
    if product_id not in products_db:
        raise HTTPException(status_code=404, detail="Product not found")
    return products_db[product_id]

@app.post("/products", response_model=ProductResponse, status_code=201, tags=["Products"])
async def create_product(product: ProductCreate, user=Depends(verify_token)):
    """Create a new product. Requires authentication."""
    global next_id
    new_product = {"id": str(next_id), **product.dict()}
    products_db[str(next_id)] = new_product
    next_id += 1
    logger.info(f"Product created: {new_product['name']} by user {user.get('user')}")
    return new_product

@app.put("/products/{product_id}", response_model=ProductResponse, tags=["Products"])
async def update_product(product_id: str, product: ProductCreate, user=Depends(verify_token)):
    """Update a product. Requires authentication."""
    if product_id not in products_db:
        raise HTTPException(status_code=404, detail="Product not found")
    products_db[product_id] = {"id": product_id, **product.dict()}
    return products_db[product_id]

@app.delete("/products/{product_id}", tags=["Products"])
async def delete_product(product_id: str, user=Depends(verify_token)):
    """Delete a product. Requires authentication."""
    if product_id not in products_db:
        raise HTTPException(status_code=404, detail="Product not found")
    del products_db[product_id]
    return {"message": f"Product {product_id} deleted"}

@app.patch("/products/{product_id}/stock", tags=["Integration"])
async def update_stock(product_id: str, request: StockUpdateRequest):
    """
    Called by Order Service to deduct stock after an order is placed.
    This is an internal integration endpoint.
    """
    if product_id not in products_db:
        raise HTTPException(status_code=404, detail="Product not found")
    product = products_db[product_id]
    if product["stock"] < request.quantity:
        raise HTTPException(status_code=400, detail="Insufficient stock")
    products_db[product_id]["stock"] -= request.quantity
    logger.info(f"Stock updated for product {product_id}: -{request.quantity}")
    return {"product_id": product_id, "new_stock": products_db[product_id]["stock"]}
