from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_list_products():
    response = client.get("/products")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert len(response.json()) >= 1

def test_get_product_by_id():
    response = client.get("/products/1")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "1"
    assert "name" in data
    assert "price" in data

def test_get_nonexistent_product():
    response = client.get("/products/9999")
    assert response.status_code == 404

def test_filter_by_category():
    response = client.get("/products?category=Electronics")
    assert response.status_code == 200
    for product in response.json():
        assert product["category"].lower() == "electronics"

def test_update_stock():
    response = client.patch("/products/1/stock", json={"quantity": 5})
    assert response.status_code == 200
    data = response.json()
    assert "new_stock" in data

def test_update_stock_insufficient():
    response = client.patch("/products/1/stock", json={"quantity": 99999})
    assert response.status_code == 400
