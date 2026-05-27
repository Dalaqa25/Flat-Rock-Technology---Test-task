# Vendor Contract Review Agent

An n8n workflow that picks up vendor contract PDFs from Gmail, extracts structured data with an LLM, validates against company policies via RAG, and routes the result automatically.

## Demo

[Loom walkthrough — 3 contracts processed end to end](https://www.loom.com/share/571c8e46845241a6ac441e6a5170e4f9)

Expected demo outcomes:

- `samples/Clean_Contract.pdf` → approved vendor, Net 30, Delaware jurisdiction → auto-processed
- `samples/Messy_Contract.pdf` → vague vendor, missing dates/payment/jurisdiction → flagged for review
- `samples/Bad_Contract.pdf` → unapproved vendor, Net 90, Texas jurisdiction, risky terms → flagged for review

## What it does

1. **Gmail trigger** polls for new emails with PDF attachments
2. **Groq (Llama 3.3 70b)** extracts 12 structured fields from the contract as JSON
3. **RAG** queries a Supabase vector store to validate the extracted data against 3 company policies
4. **Routing** — clean contracts go to the *Processed Contracts* sheet + confirmation email; flagged contracts go to the *Review Queue* sheet + alert email with specific reasons

## Stack

| Component | Tool |
|---|---|
| Orchestration | n8n |
| LLM extraction | Groq — `llama-3.3-70b-versatile` |
| Embeddings | GitHub Models — `cohere-embed-v3-english` (1024d) |
| Vector store | Supabase pgvector |
| Output | Google Sheets + Gmail |

## Repository contents

| File | Purpose |
|---|---|
| `workflow.json` | Main n8n workflow: Gmail intake, PDF extraction, LLM extraction, RAG validation, routing, Sheets, and email notifications |
| `setup_db_workflow.json` | One-time n8n workflow that embeds the policy documents into Supabase |
| `generate_setup.py` | Optional helper for generating Supabase setup SQL with GitHub Models embeddings |
| `samples/Clean_Contract.pdf` | Happy-path sample contract |
| `samples/Messy_Contract.pdf` | Ambiguous/incomplete sample contract |
| `samples/Bad_Contract.pdf` | Policy-violating sample contract |

## RAG policy documents

Three documents are embedded into Supabase at setup time:

- **Approved Vendor List** — Microsoft, AWS, Google, Datadog, Slack, Notion, Flat Rock Technology
- **Payment Terms Policy** — maximum Net 60; anything over is flagged
- **Approved Jurisdictions** — Georgia, Delaware, New York, California, United States, EU, UK, England

## Flagging logic

A contract is sent to Review Queue if any of these are true:

- Confidence score from LLM < 0.55
- More than 3 fields could not be extracted
- Vendor not found in approved vendor list (when RAG returns data)
- Payment terms exceed Net 60
- Jurisdiction not on approved list

## Setup

### 1. Supabase

Create a project at [supabase.com](https://supabase.com) and run this SQL:

```sql
create extension if not exists vector;

create table documents (
  id bigserial primary key,
  content text,
  embedding vector(1024)
);

create or replace function match_documents(
  query_embedding vector(1024),
  match_threshold float,
  match_count int
)
returns table(id bigint, content text, similarity float)
language sql stable as $$
  select id, content, 1 - (embedding <=> query_embedding) as similarity
  from documents
  where 1 - (embedding <=> query_embedding) > match_threshold
  order by similarity desc
  limit match_count;
$$;
```

### 2. Credentials needed

Replace the placeholders in both workflow files before importing:

| Placeholder | Where to get it |
|---|---|
| `YOUR_GROQ_API_KEY` | [console.groq.com](https://console.groq.com) |
| `YOUR_GITHUB_TOKEN` | GitHub → Settings → Developer settings → Personal access tokens |
| `YOUR_SUPABASE_ANON_KEY` | Supabase project → Settings → API |

Also set up in n8n credentials:
- **Gmail OAuth2** — for the trigger and sending emails
- **Google Sheets OAuth2** — for writing to the spreadsheet

### 3. Google Sheet

Create a spreadsheet with two tabs:
- `Processed Contracts`
- `Review Queue`

Both tabs need these columns: `Vendor Name`, `Contract Type`, `Payment Terms`, `Jurisdiction`, `Confidence Score`, `Policy Match`, `Status`

Update the `documentId` in both sheet nodes to your spreadsheet ID.

### 4. Import workflows

1. Import `setup_db_workflow.json` into n8n and run it once — this embeds the policy documents into Supabase
2. Import `workflow.json` and activate it

### 5. Test

Send an email to your connected Gmail account with one of the sample PDFs attached:

- `samples/Clean_Contract.pdf` → should land in *Processed Contracts*
- `samples/Messy_Contract.pdf` → should land in *Review Queue*
- `samples/Bad_Contract.pdf` → should land in *Review Queue*
