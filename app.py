import streamlit as st
import mysql.connector
import pandas as pd
from rag import get_schema, generate_sql, correct_sql,clean_sql
from config import GROQ_API_KEY
# ---------------- DATABASE FUNCTIONS ----------------

def get_databases(db_config):
    conn = mysql.connector.connect(**db_config)
    cursor = conn.cursor()
    cursor.execute("SHOW DATABASES;")
    dbs = [db[0] for db in cursor.fetchall()]
    cursor.close()
    conn.close()

    ignore = ["information_schema", "mysql", "performance_schema", "sys"]
    return [db for db in dbs if db not in ignore]


def run_query(sql, db_config, database):
    config = db_config.copy()
    config["database"] = database

    conn = mysql.connector.connect(**config)
    cursor = conn.cursor()
    cursor.execute(sql)

    rows = cursor.fetchall()
    columns = [col[0] for col in cursor.description]

    cursor.close()
    conn.close()

    return pd.DataFrame(rows, columns=columns)


# ---------------- STREAMLIT APP ----------------

st.set_page_config(page_title="RAG SQL Chatbot", layout="wide")

if "connected" not in st.session_state:
    st.session_state.connected = False

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

# ---------------- LOGIN PAGE ----------------
if not st.session_state.connected:
    st.title("RAG SQL Chatbot Login")

    host = st.text_input("Host")
    user = st.text_input("User")
    password = st.text_input("Password", type="password")
    port = st.text_input("Port", value="3306")

    if st.button("Connect"):
        try:
            db_config = {
                "host": host,
                "user": user,
                "password": password,
                "port": int(port)
            }

            databases = get_databases(db_config)

            st.session_state.connected = True
            st.session_state.db_config = db_config
            st.session_state.databases = databases
            st.session_state.chat_history = []

            st.success("Connected successfully!")
            st.rerun()

        except Exception as e:
            st.error(f"Connection failed: {e}")

# ---------------- CHAT INTERFACE ----------------
else:
    st.title("RAG SQL Chatbot")

    col1, col2 = st.columns([3, 1])

    with col1:
        selected_db = st.selectbox(
            "Select Database",
            st.session_state.databases
        )

    with col2:
        if st.button("Disconnect"):
            st.session_state.connected = False
            st.rerun()

    # Load schema once per DB
    if "schema" not in st.session_state or \
       st.session_state.get("schema_db") != selected_db:

        schema = get_schema(
            st.session_state.db_config,
            selected_db
        )
        st.session_state.schema = schema
        st.session_state.schema_db = selected_db

    with st.expander("View Database Schema"):
        st.text(st.session_state.schema)

    st.divider()

    # Show chat history
    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            if "table" in message:
                st.dataframe(message["table"])

    user_input = st.chat_input("Ask your database...")

    if user_input:
        st.session_state.chat_history.append(
            {"role": "user", "content": user_input}
        )

        with st.chat_message("user"):
            st.write(user_input)

        try:
            sql = generate_sql(
                user_input,
                selected_db,
                st.session_state.schema
            )
            sql = clean_sql(sql)

            try:
                # First attempt
                df = run_query(
                    sql,
                    st.session_state.db_config,
                    selected_db
                )

            except Exception as e:
                # Auto-correct SQL
                corrected_sql = correct_sql(
                    user_input,
                    sql,
                    str(e),
                    st.session_state.schema
                )
                correct_sql = clean_sql(corrected_sql)

                df = run_query(
                    corrected_sql,
                    st.session_state.db_config,
                    selected_db
                )

                sql = corrected_sql

            response_text = f"**SQL:**\n```sql\n{sql}\n```"

            st.session_state.chat_history.append(
                {
                    "role": "assistant",
                    "content": response_text,
                    "table": df
                }
            )

            with st.chat_message("assistant"):
                st.write(response_text)
                st.dataframe(df)

        except Exception as e:
            error_msg = f"Error: {str(e)}"
            st.session_state.chat_history.append(
                {"role": "assistant", "content": error_msg}
            )

            with st.chat_message("assistant"):
                st.error(error_msg)
