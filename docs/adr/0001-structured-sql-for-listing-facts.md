# 0001. Listing facts live in SQL; RAG is only for prose

Status: accepted

## Context
Prices, bedrooms and status are exact filters. Embeddings measure fuzzy similarity, so a vector search can return a $450k flat for 'under $400k'.

## Decision
Facts are columns queried by tools (`search_listings`, `get_listing`). pgvector search covers only descriptions, FAQ and policies, always after SQL filters. Price and availability are fetched live every turn.

## Rejected
RAG over everything (simpler, wrong for exact questions).

## Trade-off
Two retrieval paths to maintain. The embedding model name is stored per chunk and searches filter on it.
