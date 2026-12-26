import pytest

from drishti import DrishtiError, FailureCategory, Settings, urls

S = Settings()


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd", "ftp://example.com/", "javascript:alert(1)", "example.com", "http://", "http://[::1",
        "https://user:pass@example.com/", "https://example.com\\@evil.com/", "https://example.com/\r\nHost: evil",
        "http://example.com:99999/",
    ],
)  # fmt: skip
def test_refuses_bad_addresses(url: str) -> None:
    with pytest.raises(DrishtiError) as err:
        urls.normalise(url, S)
    assert err.value.category is FailureCategory.INVALID_URL


def test_refuses_other_ports() -> None:
    with pytest.raises(DrishtiError) as err:
        urls.normalise("http://example.com:22/", S)
    assert err.value.category is FailureCategory.UNSAFE_ADDRESS


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1",
        "::1", "fe80::1", "fd00::1", "::ffff:127.0.0.1", "64:ff9b::7f00:1", "2002:7f00:1::",
    ],
)  # fmt: skip
def test_private_addresses_are_not_public(address: str) -> None:
    assert not urls.is_public(address)
    with pytest.raises(DrishtiError) as err:
        urls.vetted_addresses("https://example.com/", S, lambda host, port: ["93.184.215.14", address])
    assert err.value.category is FailureCategory.UNSAFE_ADDRESS


def test_public_addresses() -> None:
    assert urls.is_public("93.184.215.14")
    assert urls.is_public("2606:2800:21f:cb07:6820:80da:af6b:8b2c")


@pytest.mark.parametrize("host", ["2130706433", "0x7f.1", "127.1", "localhost"])
def test_other_spellings_of_this_computer(host: str) -> None:
    """The check is on the address that the name leads to, so the spelling does not matter."""
    with pytest.raises(DrishtiError):
        urls.vetted_addresses(f"http://{host}/", S)


def test_unknown_host() -> None:
    def fail(host: str, port: int) -> list[str]:
        raise OSError

    for resolver in (fail, lambda host, port: []):
        with pytest.raises(DrishtiError) as err:
            urls.vetted_addresses("https://nowhere.example/", S, resolver)
        assert err.value.category is FailureCategory.NETWORK


def test_normalises() -> None:
    assert urls.normalise(" https://EXAMPLE.com:443/a b?q=र#top ", S) == "https://example.com/a%20b?q=%E0%A4%B0"
    assert urls.normalise("https://bücher.example", S) == "https://xn--bcher-kva.example/"
    assert urls.normalise("http://[2606:2800::1]/", S) == "http://[2606:2800::1]/"


def test_canonical_and_join() -> None:
    assert urls.canonical("https://E.com//a/?utm_source=x&id=2&fbclid=z#c") == "https://e.com/a/?id=2"
    assert urls.join("https://e.com/x/", "../y") == "https://e.com/y"
    assert urls.join("https://e.com/", "mailto:a@e.com") is None
    assert urls.join("https://e.com/", "http://[bad") is None


def test_same_site() -> None:
    assert urls.same_site("https://www.e.com/", "https://feeds.e.com/")
    assert not urls.same_site("https://e.com/", "https://evil-e.com/")


def test_redacts_credentials() -> None:
    text = urls.redact("https://u:p@e.com/a?api_key=abc&page=2&access_token=t")
    assert text == "https://e.com/a?api_key=***&page=2&access_token=***"
    assert urls.redact("http://[bad") == "(unreadable address)"
