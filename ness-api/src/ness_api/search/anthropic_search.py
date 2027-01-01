from anthropic import APIError, AsyncAnthropic, AuthenticationError, RateLimitError

from .base import Found, SearchError, Source, instructions, unique

# O mais barato; quem escreve a resposta final é o modelo da conversa.
MODEL = "claude-haiku-5-5"
MAX_TOKENS = 4000  # inclui o que o modelo pensa antes de responder


async def search(query: str, key: str) -> Found:
    try:
        async with AsyncAnthropic(api_key=key) as client:
            response = await client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                output_config={"effort": "low"},
                system=instructions(),
                messages=[{"role": "user", "content": f"Search the web for: {query}"}],
                # Uma pesquisa por ação: é por ela que a Anthropic cobra.
                tools=[
                    {"type": "web_search_20250305", "name": "web_search", "max_uses": 1}
                ],
            )
    except AuthenticationError as error:
        raise SearchError("The Anthropic key is not valid.") from error
    except RateLimitError as error:
        raise SearchError(
            "Anthropic refused the search: too many requests, or no credit left."
        ) from error
    except APIError as error:
        raise SearchError(f"The search failed at Anthropic: {error.message}") from error

    text, cited, found, problem, searched = "", [], [], None, False
    for block in response.content:
        if block.type == "text":
            text += block.text
            for note in block.citations or []:
                if note.type == "web_search_result_location":
                    cited.append(Source(note.title or "", note.url))
        elif block.type == "web_search_tool_result":
            if isinstance(block.content, list):
                searched = True
                found += [Source(item.title, item.url) for item in block.content]
            else:
                problem = block.content.error_code
    if not searched:
        raise SearchError(
            f"Anthropic did not complete the search ({problem or 'no search made'})."
        )
    return Found(text.strip() or "Nothing was found.", unique(cited or found[:5]))
