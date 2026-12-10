# ServiceMate — A Tool-Using Conversational Agent with Memory

## Project Information

- **Institution:** BITS Pilani WILP
- **Programme:** M.Tech Artificial Intelligence and Machine Learning
- **Course:** AIMLCZG521 — Conversational AI
- **Assignment:** Group Assignment 1
- **Group ID:** 126
- **Assigned Variant:** V19
- **Service Domain:** Library Services
- **Problem Statement:** 4 — Unreliable Back-end

## Team Members

| Name             | BITS ID     | Contribution Area                                                                                                         |
| ---------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------- |
| Muskaan Mittal   | 2025aa05875 | Core architecture, data preparation, backend tools, ReAct, baseline agent, conversation management and system integration |
| Ujjawal Tomar    | 2025ab05043 | Prompt engineering, structured output and prompting evaluation                                                            |
| Kanwarjeet Singh | 2025aa05858 | Persistent memory, retrieval strategies and cross-session evaluation                                                      |
| Manish Singhal   | 2025aa05873 | Backend reliability, model comparison and cost optimisation                                                               |

## 1. Project Overview

ServiceMate is a tool-using conversational AI assistant designed to simplify library services for registered members through natural-language interactions.

The application combines a custom ReAct agent, structured tool execution, persistent conversational memory, transactional safeguards and fault-tolerant backend operations.

### Key Features

- Book search by title, author and category.
- Book details and real-time availability checks against the local database.
- Category-based book recommendations.
- Membership status and outstanding fine inquiries.
- Reservation creation and cancellation.
- Explicit customer confirmation before transaction execution.
- Persistent conversation state and session recovery.
- Consent-based long-term memory.
- Preference modification and memory deletion.
- Backend failure simulation, bounded retries and circuit breakers.
- Baseline versus ReAct agent comparison.
- Model performance and cost optimisation.
- Interactive Streamlit interface.

## 2. Technology Stack

| Technology       | Purpose                                                |
| ---------------- | ------------------------------------------------------ |
| Python           | Core application development                           |
| Google Gemini    | LLM-based reasoning and structured output generation   |
| Google GenAI SDK | Communication with the Gemini API                      |
| SQLite           | Persistent library data, conversation state and memory |
| Pandas           | Data preparation and analysis                          |
| NumPy            | Numerical operations and evaluation                    |
| Matplotlib       | Experimental visualisation                             |
| Streamlit        | Interactive conversational interface                   |
| Pytest           | Automated component and integration testing            |
| Python-dotenv    | Environment variable management                        |
| Jupyter Notebook | Exploratory data analysis                              |
| Git and GitHub   | Version control and collaborative development          |

The ReAct reasoning loop, memory management, tool dispatch and reliability mechanisms are implemented using custom application logic.

## 3. System Architecture

ServiceMate follows a hybrid architecture combining deterministic workflows and LLM-based iterative reasoning.

The primary execution flow
