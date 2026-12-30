"""
Домашнее задание: Работа с API и сервером. Часть 1
FastAPI: три эндпоинта для данных о товарах из DummyJSON

Запуск:
    python main.py
    (или: uvicorn main:app --reload)

Документация API открывается на http://127.0.0.1:8000/docs
"""

import json
import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker

# ----------------------------------------------------------------------
# 1. Класс подключения к базе данных (из предыдущих ДЗ по SQLAlchemy)
# ----------------------------------------------------------------------

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "northwind",
    "user": "postgres",
    "password": "Пароль",
}

DATABASE_URL = "postgresql://{}:{}@{}:{}/{}".format(
    DB_CONFIG["user"],
    DB_CONFIG["password"],
    DB_CONFIG["host"],
    DB_CONFIG["port"],
    DB_CONFIG["dbname"],
)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()


# ----------------------------------------------------------------------
# 2. Модели таблиц (те же, что в ДЗ SQLAlchemy часть 2)
# ----------------------------------------------------------------------

class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)


class Brand(Base):
    __tablename__ = "brands"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(String)
    price = Column(Float, default=0)
    stock = Column(Integer, default=0)
    category_id = Column(Integer, ForeignKey("categories.id"))
    brand_id = Column(Integer, ForeignKey("brands.id"))


Base.metadata.create_all(engine)


# ----------------------------------------------------------------------
# 3. Заполнение базы данными из products.json (если база пустая)
# ----------------------------------------------------------------------

def seed_if_empty() -> None:
    """Наполняет таблицы данными из products.json, лежащего рядом со скриптом."""
    with SessionLocal() as session:
        if session.query(Product).count() > 0:
            print("В базе уже есть товары - заполнение пропущено")
            return

        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "products.json")
        if not os.path.exists(path):
            print("products.json не найден - база осталась пустой")
            return

        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        products = data.get("products", data) if isinstance(data, dict) else data

        category_cache: dict = {}
        brand_cache: dict = {}

        for item in products:
            category_name = item.get("category") or "Без категории"
            if category_name not in category_cache:
                category = Category(name=category_name)
                session.add(category)
                session.flush()
                category_cache[category_name] = category.id

            brand_name = item.get("brand") or "Без бренда"
            if brand_name not in brand_cache:
                brand = Brand(name=brand_name)
                session.add(brand)
                session.flush()
                brand_cache[brand_name] = brand.id

            session.add(Product(
                id=item.get("id"),
                title=item.get("title"),
                description=item.get("description"),
                price=item.get("price", 0),
                stock=item.get("stock", 0),
                category_id=category_cache[category_name],
                brand_id=brand_cache[brand_name],
            ))

        session.commit()
        print("База заполнена: {} категорий, {} брендов, {} товаров".format(
            len(category_cache), len(brand_cache), len(products)))


# ----------------------------------------------------------------------
# 4. FastAPI: три эндпоинта по заданию
# ----------------------------------------------------------------------

app = FastAPI(
    title="DummyJSON API",
    description="API для получения данных о товарах из базы данных",
    version="1.0.0",
)


class ProductUpdate(BaseModel):
    """Схема запроса на обновление товара: все поля необязательные."""
    title: str | None = None
    price: float | None = None
    stock: int | None = None


@app.get("/")
def root():
    """Список доступных эндпоинтов."""
    return {
        "endpoints": {
            "GET /brands": "получение всех брендов",
            "GET /products/{id}": "получение товара по ID",
            "PUT /products/{id}/update": "обновление одного товара",
        }
    }


# 01-А. Получение всех брендов /brands
@app.get("/brands")
def get_brands():
    """Возвращает список всех брендов из базы данных."""
    with SessionLocal() as session:
        brands = session.query(Brand).order_by(Brand.id).all()

    result = [{"id": b.id, "name": b.name} for b in brands]

    # вывод данных на экран (консоль сервера)
    print("\n=== GET /brands ===")
    print("Найдено брендов:", len(result))
    for item in result:
        print("  {}: {}".format(item["id"], item["name"]))

    return result


# 01-C. Получение товара по id /products/{id}
@app.get("/products/{product_id}")
def get_product(product_id: int):
    """Возвращает товар по его ID."""
    with SessionLocal() as session:
        product = session.get(Product, product_id)

    if product is None:
        raise HTTPException(status_code=404, detail="Товар с id={} не найден".format(product_id))

    brand_name = None
    if product.brand_id is not None:
        brand = session.get(Brand, product.brand_id)
        brand_name = brand.name if brand else None

    result = {
        "id": product.id,
        "title": product.title,
        "description": product.description,
        "price": product.price,
        "stock": product.stock,
        "brand": brand_name,
    }

    print("\n=== GET /products/{} ===".format(product_id))
    print("  Название: {}".format(result["title"]))
    print("  Цена: {}".format(result["price"]))

    return result


# 01-Б. Обновление одного товара /products/{id}/update
@app.put("/products/{product_id}/update")
def update_product(product_id: int, data: ProductUpdate):
    """Обновляет товар по его ID и возвращает обновлённую запись."""
    with SessionLocal() as session:
        product = session.get(Product, product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="Товар с id={} не найден".format(product_id))

        # применяем только переданные поля
        updates = data.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(product, field, value)
        session.commit()

        result = {
            "id": product.id,
            "title": product.title,
            "description": product.description,
            "price": product.price,
            "stock": product.stock,
            "brand_id": product.brand_id,
        }

    print("\n=== PUT /products/{}/update ===".format(product_id))
    print("  Обновлены поля:", updates or "(ничего не передано)")
    print("  Товар после обновления:", result)

    return result


# ----------------------------------------------------------------------
# 5. Запуск
# ----------------------------------------------------------------------

if __name__ == "__main__":
    seed_if_empty()
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
