"""
Tests for security/pcap_parser.py and the live CVE lookups.
"""

import pytest

from aegisstack.security.pcap_parser import PcapParser
from aegisstack.security.vulnerability import VulnerabilityExplainer

TSHARK_FIELDS = """1\t10.0.0.5\t8.8.8.8\t54321\t53\t\tDNS\t\texample.com
2\t10.0.0.5\t93.184.216.34\t54322\t80\t\tHTTP\t\t\t
3\t10.0.0.5\t10.0.0.99\t40000\t23\t\tTCP\t\t
4\t10.0.0.5\t10.0.0.99\t40001\t4444\t\tTCP\t\t
"""

VERBOSE_DUMP = """Frame 1: 74 bytes on wire (592 bits), 74 bytes captured
Internet Protocol Version 4, Src: 192.168.1.10, Dst: 8.8.8.8
Transmission Control Protocol, Src Port: 53124, Dst Port: 443
"""


@pytest.fixture
def parser():
    return PcapParser()


def test_parses_tshark_fields(parser):
    result = parser.analyze(raw_output=TSHARK_FIELDS)
    assert "PACKET CAPTURE ANALYSIS REPORT" in result
    assert "10.0.0.5" in result


def test_detects_packet_count(parser):
    result = parser.analyze(raw_output=TSHARK_FIELDS)
    assert "Packets   : 4" in result


def test_flags_sensitive_port(parser):
    result = parser.analyze(raw_output=TSHARK_FIELDS)
    assert "23" in result
    assert "Telnet" in result or "telnet" in result.lower()


def test_flags_metasploit_port(parser):
    result = parser.analyze(raw_output=TSHARK_FIELDS)
    assert "4444" in result


def test_parses_verbose_dump(parser):
    result = parser.analyze(raw_output=VERBOSE_DUMP)
    assert "PACKET CAPTURE ANALYSIS REPORT" in result
    assert "192.168.1.10" in result


def test_empty_input(parser):
    result = parser.analyze(raw_output="")
    assert "❌" in result


def test_unrecognised_input(parser):
    result = parser.analyze(raw_output="hello world\nnothing here")
    assert "No packets recognised" in result or "⚠" in result


def test_stats_counts_packets(parser):
    packets, flows = parser.stats(TSHARK_FIELDS)
    assert packets == 4
    assert flows >= 1


def test_missing_pcap_file(parser):
    result = parser.analyze_pcap("/nonexistent/file.pcap")
    assert "❌" in result


def test_http_host_listed(parser):
    result = parser.analyze(raw_output=TSHARK_FIELDS)
    assert "HTTP HOSTS:" in result
    assert "• example.com" in result


def test_live_lookup_parses_nvd_payload():
    explainer = VulnerabilityExplainer()
    payload = {
        "vulnerabilities": [
            {
                "cve": {
                    "id": "CVE-1999-0001",
                    "published": "1999-01-01T00:00:00.000",
                    "descriptions": [{"lang": "en", "value": "Example vulnerability."}],
                    "metrics": {"cvssMetricV31": [{"cvssData": {"baseSeverity": "CRITICAL", "baseScore": 9.8}}]},
                    "references": [{"url": "https://example.invalid/advisory"}],
                }
            }
        ]
    }
    data = explainer._parse_nvd(payload)
    assert data["severity"] == "CRITICAL"
    assert data["score"] == 9.8
    assert "Example vulnerability." in data["description"]


def test_live_lookup_parses_circl_payload():
    explainer = VulnerabilityExplainer()
    payload = {
        "id": "CVE-1999-0002",
        "summary": "Another issue.",
        "cvss": "7.5",
        "references": ["https://example.invalid/circl"],
    }
    data = explainer._parse_circl(payload)
    assert data["severity"] == "HIGH"
    assert data["score"] == 7.5


def test_score_to_severity_mapping():
    explainer = VulnerabilityExplainer()
    assert explainer._score_to_severity(9.9) == "CRITICAL"
    assert explainer._score_to_severity(7.0) == "HIGH"
    assert explainer._score_to_severity(4.5) == "MEDIUM"
    assert explainer._score_to_severity(1.0) == "LOW"
    assert explainer._score_to_severity(0) == "UNKNOWN"


def test_unknown_cve_offline_mentions_live_option():
    explainer = VulnerabilityExplainer()
    result = explainer.explain("CVE-1999-9999")
    assert "not in the local knowledge base" in result
    assert "live" in result.lower()


def test_offline_explainer_skips_network():
    explainer = VulnerabilityExplainer(offline=True)
    result = explainer.explain("CVE-1999-9999", live=True)
    assert "not in the local knowledge base" in result


def test_local_kb_has_new_entries():
    explainer = VulnerabilityExplainer()
    assert "Heartbleed" in explainer.explain("CVE-2014-0160")
    assert "BlueKeep" in explainer.explain("CVE-2019-0708")
