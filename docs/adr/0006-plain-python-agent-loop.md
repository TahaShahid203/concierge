# 0006. A plain Python agent loop, no framework

Status: accepted

## Context
The loop (call model, run tools, repeat) is small and we need to control, test and trace every step.

## Decision
About 100 lines in `agent/loop.py`, Pydantic schemas, provider adapters behind a Protocol. No LangChain/LangGraph/n8n here.

## Rejected
LangChain/LangGraph.

## Trade-off
Some buyers ask for a framework; it is a thin layer to add at the edge.
