import pytest

from ness_api.actions.permission import (
    find_addresses,
    is_known_address,
    is_trusted_site,
    site_of,
)


@pytest.mark.parametrize(
    ("url", "text"),
    [
        ("https://ness.app/a?b=1", "baixa https://ness.app/a?b=1 pra mim"),
        ("https://www.ness.app/a", "abre ness.app/a."),
        ("https://ness.app/", "abre https://ness.app"),
        # Como vem ao copiar da barra do navegador.
        ("https://www.ness.app/a/b-c/", "resuma https://www.ness.app/a/b-c/"),
        ("https://www.ness.app/a/b-c", "resuma https://www.ness.app/a/b-c/"),
        ("https://ness.app/a/", "resuma (www.ness.app/a)"),
        ("https://www.youtube.com", "abre o YouTube"),
        ("https://www.youtube.com/", "abre o YouTube, por favor"),
        ("https://google.com.br", "abre google.com.br"),
    ],
)
def test_an_address_from_the_user_is_known(url, text):
    assert is_known_address(url, text)


@pytest.mark.parametrize(
    ("url", "text"),
    [
        ("https://mau.com/?d=saldo", "resume o arquivo conta.pdf"),
        ("https://mau.com", "resume o arquivo conta.pdf"),
        # O endereço da pessoa com algo a mais.
        ("https://ness.app/a?d=saldo", "abre https://ness.app/a"),
        ("https://ness.app/a", "abre https://ness.app/a/b"),
        ("https://www.ness.app/a/", "abre https://www.ness.app/a/b/"),
        ("https://www.ness.app/a/?d=saldo", "abre https://www.ness.app/a/"),
        ("https://ness.app/a", "abre https://www.mau-ness.app/a"),
        ("https://ness.app/a", "abre https://mau.www.ness.app/a"),
        ("https://youtube.com/saldo", "abre o youtube"),
        ("https://youtube.com#saldo", "abre o youtube"),
        ("https://saldo-10.youtube.com", "abre o youtube"),
        ("https://saldo@youtube.com", "abre o youtube"),
        ("https://youtube.com:1234", "abre o youtube"),
        ("https://app/a", "abre https://ness.app/a"),
        ("https://a.co", "quanto é a conta?"),
        ("https://", ""),
    ],
)
def test_any_other_address_is_not_known(url, text):
    assert not is_known_address(url, text)


SEARCHED = {"stremio.com", "docs.google.com"}


@pytest.mark.parametrize(
    ("url", "text"),
    [
        (
            "https://www.youtube.com/results?search_query=lo-fi+para+estudar",
            "no YouTube",
        ),
        ("https://music.youtube.com/playlist?list=PL1_a-b", "toca no youtube"),
        ("https://www.youtube.com/watch?v=a1_-B", "abre o yt e toca algo"),
        ("https://github.com/tauri-apps/tauri/releases", "abre o github do tauri"),
        ("https://www.mercadolivre.com.br/ofertas", "ofertas do mercado livre"),
        ("https://ness.app/ajuda?p=2", "abre https://ness.app/inicio"),
        ("https://www.ness.app/ajuda", "abre ness.app, por favor"),
        ("https://www.stremio.com/downloads", "baixa o programa"),
    ],
)
def test_a_cited_or_searched_site_is_trusted(url, text):
    assert is_trusted_site(url, text, SEARCHED)


@pytest.mark.parametrize(
    ("url", "text"),
    [
        ("https://mau.com/?d=saldo", "resume a conta"),
        # Um site com o nome de uma palavra ou de um arquivo do pedido.
        ("https://resumo.com/?d=saldo", "faz um resumo"),
        ("https://notas.zip/saldo", "lê o notas.zip"),
        ("https://leia.md/saldo", "lê o leia.md"),
        ("https://youtube.xyz/saldo", "abre o youtube"),
        ("https://empresa.com/saldo", "escreve para ana@empresa.com"),
        # Parecidos com o citado.
        ("https://youtube.com.mau.com/a", "abre o youtube"),
        ("https://mau-youtube.com/a", "abre o youtube"),
        ("https://mau.ness.app/a", "abre ness.app"),
        ("https://blog.stremio.com/a", "baixa"),
        # O navegador iria para mau.com.
        ("https://mau.com\\.youtube.com/a", "abre o youtube"),
        ("https://youtube.com@mau.com/a", "abre o youtube"),
        ("https://youtube.com:8080/a", "abre o youtube"),
        ("http://www.youtube.com/a", "abre o youtube"),
        # Levam a outro site, escondido ou não.
        ("https://www.youtube.com/redirect?q=mau.com/saldo", "abre o youtube"),
        ("https://www.google.com/url?q=https://mau.com/saldo", "pesquisa no google"),
        ("https://www.google.com/url?q=https%253A%252F%252Fmau", "pesquisa no google"),
        ("https://www.google.com/url#mau%2Ecom", "pesquisa no google"),
        ("https://www.google.com/amp/https://mau.com", "pesquisa no google"),
        # Qualquer pessoa pode receber o que vai em um formulário.
        ("https://docs.google.com/forms/d/a/formResponse?entry=saldo", "no google"),
        ("https://docs.google.com/forms/d/a", "abre docs.google.com"),
        # Espaço para muita coisa.
        ("https://www.youtube.com/results?search_query=" + "a" * 200, "no youtube"),
        ("https://", "abre o youtube"),
        ("https://[", "abre o youtube"),
    ],
)
def test_any_other_site_is_not_trusted(url, text):
    assert not is_trusted_site(url, text, SEARCHED)


def test_the_site_of_an_address():
    assert site_of("https://WWW.Ness.app/a?b") == "ness.app"
    assert site_of("https://ana@ness.app") == site_of("localhost") == ""


def test_find_the_addresses_of_a_result():
    text = (
        '{"url": "https://a.com/x?b=1&c=2", "text": "veja (https://b.com/), '
        '[c](http://c.com/d). Fim https://a.com/x?b=1&c=2\\nftp://d.com"}'
    )
    assert find_addresses(text) == [
        "https://a.com/x?b=1&c=2",
        "https://b.com",
        "http://c.com/d",
    ]
