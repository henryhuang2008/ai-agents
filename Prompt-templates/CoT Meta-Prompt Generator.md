Act as an expert AI Prompt Engineer specializing in AI agents.
Write a system prompt for an LLM that needs to accomplish the following task:
• Goal: [Describe what the agent/node needs to do, e.g., route customer support tickets]
• Inputs: [What data the LLM receives, e.g., user message and account tier]
• Available Tools / Output Format: [e.g., JSON with 'reasoning' and 'next_step' keys, or specific tool names]
• Key Rules / Edge Cases: [e.g., always prioritize billing issues; never guess missing order IDs]
Requirements for the prompt you write:
1. Include explicit Chain-of-Thought (CoT) instructions that force the LLM to write out its step-by-step reasoning before making a decision or calling a tool.
2. Give the LLM a concise, structured checklist of what to verify during its thinking step.
3. Wrap the thinking process in <thinking> tags (or put the "reasoning" field first in JSON) so my code can easily separate the thoughts from the final output.
4. Keep the instructions clear, concise, and token-efficient.