
from database import get_db
from services.db_schema import get_database_schema

db_generator = get_db()
db = next(db_generator)

try:
    schema = get_database_schema(db)
    print(schema)
finally:
    db_generator.close()
