import urllib.request
import json
import os

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
API_URL = "https://models.inference.ai.azure.com/embeddings"
EMBEDDING_MODEL = "cohere-embed-v3-english"
EMBEDDING_DIMENSIONS = 1024

policies = [
    "Approved Vendor List: Microsoft, Amazon Web Services, Google, Datadog, Slack, Notion, Flat Rock Technology.",
    "Payment Terms Policy: The maximum acceptable payment terms are Net 60. Anything exceeding Net 60 must be flagged for financial review.",
    "Approved Jurisdictions: Our company only accepts contracts governed by the laws of Georgia, Delaware, New York, California, United States, EU, UK, or England."
]

def get_embedding(text):
    if not GITHUB_TOKEN:
        raise RuntimeError("Set GITHUB_TOKEN before running this script.")

    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Content-Type": "application/json",
    }
    data = json.dumps({
        "input": [text],
        "model": EMBEDDING_MODEL,
    }).encode("utf-8")
    req = urllib.request.Request(API_URL, data=data, headers=headers)
    response = urllib.request.urlopen(req)
    result = json.loads(response.read().decode("utf-8"))

    if result.get("data") and result["data"][0].get("embedding"):
        return result["data"][0]["embedding"]
    return None

sql_script = """
-- 1. Enable the pgvector extension to work with embedding vectors
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Create the documents table
CREATE TABLE IF NOT EXISTS documents (
  id BIGSERIAL PRIMARY KEY,
  content TEXT,
  embedding VECTOR(1024)
);

-- 3. Create the match_documents RPC function
CREATE OR REPLACE FUNCTION match_documents (
  query_embedding VECTOR(1024),
  match_threshold FLOAT,
  match_count INT
)
RETURNS TABLE (
  id BIGINT,
  content TEXT,
  similarity FLOAT
)
LANGUAGE sql STABLE
AS $$
  SELECT
    documents.id,
    documents.content,
    1 - (documents.embedding <=> query_embedding) AS similarity
  FROM documents
  WHERE 1 - (documents.embedding <=> query_embedding) > match_threshold
  ORDER BY documents.embedding <=> query_embedding
  LIMIT match_count;
$$;

-- 4. Insert dummy policies with their pre-calculated embeddings
TRUNCATE TABLE documents;
"""

print(f"Generating embeddings via GitHub Models ({EMBEDDING_MODEL})...")
for policy in policies:
    emb = get_embedding(policy)
    if emb:
        emb_str = "[" + ",".join(map(str, emb)) + "]"
        safe_policy = policy.replace("'", "''")
        sql_script += f"\\nINSERT INTO documents (content, embedding) VALUES ('{safe_policy}', '{emb_str}');"
    else:
        print(f"Failed to get embedding for: {policy}")

with open("setup_supabase.sql", "w") as f:
    f.write(sql_script)
print("Successfully created setup_supabase.sql!")
