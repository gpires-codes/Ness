from openai import APIError, AsyncOpenAI, AuthenticationError, RateLimitError

from .base import Found, SearchError, Source, instructions, unique

# O mais barato; quem escreve a resposta final é o modelo da conversa.
MODEL = "gpt-6-luna"
MAX_OUTPUT_TOKENS = 1500


async def search(query: str, key: str) -> Found:
    try:
        async with AsyncOpenAI(api_key=key) as client:
            response = await client.responses.create(
                model=MODEL,
                reasoning={"effort": "none"},
                instructions=instructions(),
                input=query,
                tools=[
                    {
                        "type": "web_search",
                        "search_context_size": "low",
                        # Sem isto, a pesquisa seria feita como se fosse dos EUA.
                        "user_location": {"type": "approximate"},
                    }
                ],
                # Uma pesquisa por ação: é por ela que a OpenAI cobra.
                tool_choice="required",
                max_tool_calls=1,
                include=["web_search_call.action.sources"],
                max_output_tokens=MAX_OUTPUT_TOKENS,
                store=False,
            )
    except AuthenticationError as error:
        raise SearchError("The OpenAI key is not valid.") from error
    except RateLimitError as error:
        raise SearchError(
            "OpenAI refused the search: too many requests, or no credit left."
        ) from error
    except APIError as error:
        raise SearchError(f"The search failed at OpenAI: {error.message}") from error

    cited, consulted, searched = [], [], False
    for item in response.output:
        if item.type == "web_search_call":
            searched = searched or item.status == "completed"
            for source in getattr(item.action, "sources", None) or []:
                consulted.append(Source("", source.url))
        elif item.type == "message":
            for part in item.content:
                for note in getattr(part, "annotations", None) or []:
                    if note.type == "url_citation":
                        cited.append(Source(note.title, note.url))
    if not searched:
        raise SearchError("OpenAI did not complete the search.")
    text = response.output_text.strip()
    return Found(text or "Nothing was found.", unique(cited or consulted[:5]))
