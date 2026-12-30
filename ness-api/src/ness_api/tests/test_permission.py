import pytest

from ness_api.actions.permission import find_addresses, is_known_address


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
