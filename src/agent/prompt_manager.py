
import json
from pathlib import Path

from src.agent.llm_client import LLMClient, LLMError
from src.agent.output_schema import validate_output
from src.tools.tool_registry import get_tool_definitions


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPT_DIR = PROJECT_ROOT / "prompts"


class PromptManager:

    def __init__(
        self,
        llm=None,
        version="v2",
        approach=None,
        max_retries=1
    ):

        if version not in {"v1", "v2"}:
            raise ValueError("Invalid prompt version")

        if approach not in {None, "zero_shot", "few_shot"}:
            raise ValueError("Invalid prompting approach")

        if type(max_retries) is not int or not 0 <= max_retries <= 2:
            raise ValueError("Invalid retry limit")

        self.llm = llm if llm is not None else LLMClient()
        self.version = version
        self.approach = approach
        self.max_retries = max_retries
        self.system_prompt = self.load_prompt()

    def load_prompt(self):
        """Load the selected system prompt."""

        path = PROMPT_DIR / (
            f"system_prompt_{self.version}.txt"
        )

        prompt = path.read_text(encoding="utf-8")

        if self.approach == "zero_shot":
            prompt = prompt.split("\nEXAMPLES", 1)[0]

        elif self.approach == "few_shot":
            if self.version == "v1":
                raise ValueError(
                    "Few-shot examples are available in V2"
                )

        return prompt.strip()

    def build_prompt(
        self,
        customer_message,
        context=None,
        observations=None
    ):
        """Construct the input provided to the LLM."""

        payload = {
            "customer_message": customer_message,
            "conversation_context": context or {},
            "tool_observations": observations or [],
            "available_tools": get_tool_definitions()
        }

        return json.dumps(
            payload,
            ensure_ascii=False,
            indent=2
        )

    def get_decision(
        self,
        customer_message,
        *,
        context=None,
        observations=None,
        session_id=None,
        test_case_id=None,
        temperature=None,
        stage="understand"
    ):

        original_prompt = self.build_prompt(
            customer_message,
            context,
            observations
        )

        current_prompt = original_prompt

        validation_failures = 0
        last_error = None
        attempts = []

        for attempt in range(self.max_retries + 1):

            try:

                result = self.llm.generate(
                    current_prompt,
                    system_prompt=self.system_prompt,
                    structured=True,
                    temperature=temperature,
                    stage=stage if attempt == 0 else "repair",
                    session_id=session_id,
                    test_case_id=test_case_id
                )

                attempts.append(result["usage"])

                decision = validate_output(result["data"])

                return {
                    "success": True,
                    "decision": decision,
                    "attempts": attempt + 1,
                    "validation_failures": validation_failures,
                    "recovered": attempt > 0,
                    "usage": attempts
                }

            except (ValueError, LLMError) as error:

                validation_failures += 1

                last_error = (
                    str(error)
                    if isinstance(error, ValueError)
                    else "LLM response could not be processed"
                )

                correction = {
                    "validation_error": last_error,
                    "instruction": (
                        "Regenerate the decision as a valid "
                        "JSON object. Follow the system prompt "
                        "and available tool schemas. "
                        "Do not invent missing information."
                    )
                }

                current_prompt = (
                    original_prompt
                    + "\n\nCORRECTION REQUEST:\n"
                    + json.dumps(correction)
                )

        return {
            "success": False,
            "decision": {
                "intent": "processing_error",
                "action": "respond",
                "tool_name": None,
                "arguments": {},
                "message": (
                    "I'm sorry, I couldn't process your "
                    "request correctly. Please try again."
                )
            },
            "attempts": self.max_retries + 1,
            "validation_failures": validation_failures,
            "recovered": False,
            "error": last_error,
            "usage": attempts
        }
