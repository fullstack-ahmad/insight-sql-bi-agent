import os
import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

# 1. Page Config & Header
st.set_page_config(page_title="InsightSQL - AI BI Analyst", page_icon="📊", layout="wide")
st.title("📊 InsightSQL — AI Business Intelligence & Data Analyst")
st.markdown("Ask business questions in plain English. Automatically generates safe SQL, live data tables, and visual charts.")

# 2. Initialize Gemini Client
api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
if not api_key:
    st.error("⚠️ GEMINI_API_KEY is missing. Please add it in Streamlit App Settings -> Secrets.")
    st.stop()

client = genai.Client(api_key=api_key)
DB_FILE = "bi_data.db"

# 3. Initialize Default Sales Database
def init_default_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS business_data (sale_id INTEGER PRIMARY KEY, date TEXT, city TEXT, product TEXT, category TEXT, quantity INTEGER, revenue REAL)")
    cursor.execute("SELECT COUNT(*) FROM business_data")
    if cursor.fetchone()[0] == 0:
        sample_sales = [
            (1, "2026-11-01", "Lahore", "Laptop Pro 15", "Electronics", 5, 6000.0),
            (2, "2026-11-02", "Karachi", "Wireless Mouse", "Accessories", 20, 500.0),
            (3, "2026-11-03", "Islamabad", "4K Monitor", "Electronics", 8, 2400.0),
            (4, "2026-11-04", "Lahore", "Mechanical Keyboard", "Accessories", 15, 1200.0),
            (5, "2026-11-05", "Karachi", "Laptop Pro 15", "Electronics", 7, 8400.0),
            (6, "2026-11-06", "Sargodha", "4K Monitor", "Electronics", 4, 1200.0),
            (7, "2026-11-07", "Islamabad", "Wireless Mouse", "Accessories", 30, 750.0),
            (8, "2026-11-08", "Karachi", "Noise-Canceling Headphones", "Audio", 10, 1500.0)
        ]
        cursor.executemany("INSERT INTO business_data VALUES (?, ?, ?, ?, ?, ?, ?)", sample_sales)
        conn.commit()
    conn.close()

init_default_db()

# 4. Sidebar: Upload Custom CSV
with st.sidebar:
    st.header("📁 Dataset Controls")
    uploaded_csv = st.file_uploader("Upload Your Own CSV (Optional)", type=["csv"])
    if uploaded_csv is not None:
        df_csv = pd.read_csv(uploaded_csv)
        df_csv.columns = [c.strip().replace(" ", "_").lower() for c in df_csv.columns]
        conn = sqlite3.connect(DB_FILE)
        df_csv.to_sql("business_data", conn, if_exists="replace", index=False)
        conn.close()
        st.success(f"Loaded {len(df_csv)} rows!")
    
    if st.button("Reset to Default Sales Data"):
        conn = sqlite3.connect(DB_FILE)
        conn.execute("DROP TABLE IF EXISTS business_data")
        conn.close()
        init_default_db()
        st.info("Default dataset restored.")

# 5. Schema & Security Functions
def get_table_schema():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(business_data)")
    cols = cursor.fetchall()
    sample_df = pd.read_sql_query("SELECT * FROM business_data LIMIT 3", conn)
    conn.close()
    col_desc = "\n".join([f"- {c[1]} ({c[2]})" for c in cols])
    return f"Table: business_data\nColumns:\n{col_desc}\n\nSample Rows:\n{sample_df.to_string(index=False)}"

class SQLResponse(BaseModel):
    sql_query: str = Field(description="Valid SQLite SELECT query for table 'business_data'")
    business_insight: str = Field(description="Clear 1-sentence explanation of what this query finds")

def is_safe_sql(query: str) -> bool:
    clean_q = query.strip().upper()
    forbidden = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE", "REPLACE"]
    return clean_q.startswith("SELECT") and not any(word in clean_q for word in forbidden)

# 6. Main Interface
col1, col2 = st.columns([1, 2])

with col1:
    question = st.text_area("Ask a Business Question:", value="Which city generated the highest total revenue?", height=100)
    run_query = st.button("🚀 Run AI Query", type="primary", use_container_width=True)
    st.markdown("**Try these examples:**\n- *Show total revenue by category*\n- *List all sales in Karachi*\n- *What is the average revenue per order?*")

with col2:
    if run_query and question.strip():
        with st.spinner("Analyzing database schema & generating SQL..."):
            schema = get_table_schema()
            prompt = f"Convert this question into a valid SQLite SELECT query for table 'business_data'.\n\n{schema}\n\nQuestion: {question}"
            
            ai_res = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=SQLResponse,
                    temperature=0.0
                )
            )
            sql = ai_res.parsed.sql_query
            st.info(f"💡 **Analysis:** {ai_res.parsed.business_insight}")
            st.code(sql, language="sql")

            if is_safe_sql(sql):
                try:
                    conn = sqlite3.connect(DB_FILE)
                    res_df = pd.read_sql_query(sql, conn)
                    conn.close()
                    st.dataframe(res_df, use_container_width=True)

                    num_cols = res_df.select_dtypes(include=["number"]).columns.tolist()
                    cat_cols = res_df.select_dtypes(exclude=["number"]).columns.tolist()
                    if num_cols and cat_cols and 1 < len(res_df) <= 15:
                        fig, ax = plt.subplots(figsize=(6, 3.5))
                        ax.bar(res_df[cat_cols[0]].astype(str), res_df[num_cols[0]], color="#3b82f6")
                        ax.set_title(f"{num_cols[0].title()} by {cat_cols[0].title()}")
                        plt.xticks(rotation=20)
                        st.pyplot(fig)
                except Exception as e:
                    st.error(f"SQL Error: {e}")
            else:
                st.error("🚨 Security Block: Only read-only SELECT queries are permitted.")

with st.expander("🗄️ Preview Database Table"):
    conn = sqlite3.connect(DB_FILE)
    st.dataframe(pd.read_sql_query("SELECT * FROM business_data LIMIT 15", conn), use_container_width=True)
    conn.close()
