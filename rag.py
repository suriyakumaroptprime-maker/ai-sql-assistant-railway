import mysql.connector
from groq import Groq
from config import GROQ_API_KEY

client = Groq(api_key=GROQ_API_KEY)

# ---------------- SCHEMA RETRIEVAL ----------------
def get_schema(db_config, database):
    config = db_config.copy()
    config["database"] = database

    conn = mysql.connector.connect(**config)
    cursor = conn.cursor()

    cursor.execute("SHOW TABLES;")
    tables = [t[0] for t in cursor.fetchall()]

    schema_text = "DATABASE SCHEMA:\n"

    for table in tables:
        cursor.execute(f"DESCRIBE {table};")
        columns = cursor.fetchall()

        schema_text += f"\nTable: {table}\nColumns:\n"
        for col in columns:
            schema_text += f"- {col[0]} ({col[1]})\n"

    # Foreign key relationships
    cursor.execute("""
        SELECT
            TABLE_NAME,
            COLUMN_NAME,
            REFERENCED_TABLE_NAME,
            REFERENCED_COLUMN_NAME
        FROM information_schema.KEY_COLUMN_USAGE
        WHERE
            REFERENCED_TABLE_NAME IS NOT NULL
            AND TABLE_SCHEMA = %s;
    """, (database,))

    relations = cursor.fetchall()

    if relations:
        schema_text += "\nRelationships:\n"
        for r in relations:
            schema_text += (
                f"- {r[0]}.{r[1]} → {r[2]}.{r[3]}\n"
            )

    cursor.close()
    conn.close()

    return schema_text


# ---------------- SQL GENERATION ----------------
def generate_sql(question, database, schema):
    prompt = f"""
You are an expert MySQL query generator.

{schema}

Rules:
- Use only tables and columns from the schema.
- Follow relationships when joining tables.
- If the question contains "each", "per", or "by",
  use GROUP BY or window functions.
- Do not use global LIMIT unless asked.
- Return ONLY SQL.
- No explanations.
- No backticks.

Question:
{question}
"""

    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "user", "content": prompt}]
    )

    return response.choices[0].message.content.strip()


# ---------------- SQL CORRECTION ----------------
def correct_sql(question, bad_sql, error_msg, schema):
    prompt = f"""
You are an expert MySQL query fixer.

{schema}

The following SQL produced an error.

Question:
{question}

SQL:
{bad_sql}

Error:
{error_msg}

Fix the SQL using the schema.

Rules:
- Return ONLY the corrected SQL.
- No explanations.
- No backticks.
"""

    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "user", "content": prompt}]
    )

    return response.choices[0].message.content.strip()


def clean_sql(sql):
    sql = sql.strip()

    # Remove markdown blocks
    sql = sql.replace("```sql", "")
    sql = sql.replace("```", "")
    sql = sql.replace("sql", "", 1) if sql.lower().startswith("sql") else sql

    return sql.strip()