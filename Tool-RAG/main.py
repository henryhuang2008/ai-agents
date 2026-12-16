from tool_rag import run_workflow


QUESTION = "Did you receive my return for ORD-1042, and when will I get my refund?"


if __name__ == "__main__":
    result = run_workflow(QUESTION)
    print(result["answer"])
    print(f"Retrieved tools: {', '.join(result['shortlist']) or '(none)'}")
    print(f"Executed tools: {', '.join(result['executed_tools']) or '(none)'}")
