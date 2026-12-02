"""
PCAP Parser - Analyze Wireshark/tshark text exports of network captures.

The parser never touches binary PCAP files directly. It consumes textual
exports produced by Wireshark or tshark, for example:

    tshark -r capture.pcap -T fields \
        -e frame.number -e ip.src -e ip.dst -e tcp.dstport -e _ws.col.Protocol

or a verbose dump created with `tshark -V` / "Export Packet Dissections as Text".
"""

import os
import re
import shutil
import subprocess
from collections import Counter
from datetime import datetime

# Ports that are worth flagging in a packet capture.
SUSPICIOUS_PORTS = {
    23: ("Telnet", "HIGH", "Clear-text interactive protocol — credentials exposed."),
    21: ("FTP", "HIGH", "Clear-text file transfer — credentials exposed."),
    4444: ("Metasploit", "CRITICAL", "Default Metasploit handler port."),
    5555: ("Android Debug", "HIGH", "Common debug bridge port exposed to the network."),
    6666: ("IRC", "MEDIUM", "IRC is frequently used for command and control."),
    31337: ("Elite/Back Orifice", "CRITICAL", "Well-known backdoor port."),
}

# Ports used by common remote access trojans.
RAT_PORTS = {48101: "Poison Ivy", 54354: "njRAT", 1098: "Sauron", 1337: "Common backdoor"}

DNS_LABEL_THRESHOLD = 40
DNS_TUNNEL_MIN_SUBDOMAINS = 4
MAX_SAMPLE_DOMAINS = 15


class PcapParser:
    """Parse tshark/Wireshark text exports and surface security-relevant findings."""

    def __init__(self, tshark_path: str = "tshark", tshark_timeout: int = 60):
        self.tshark_path = tshark_path
        self.tshark_timeout = tshark_timeout

    def analyze(self, raw_output: str | None = None, file_path: str | None = None) -> str:
        """Analyze a tshark/Wireshark text export."""
        if file_path:
            try:
                with open(file_path, errors="replace") as f:
                    raw_output = f.read()
            except Exception as e:
                return f"❌ Error reading capture export: {e}"

        if not raw_output or not raw_output.strip():
            return "❌ No capture data provided. Pass raw_output= or file_path=."

        packets = self._parse_packets(raw_output)
        if not packets:
            return (
                "⚠ No packets recognised in the input.\n\n"
                "Expected either tshark field output (tab separated) or a verbose\n"
                "Wireshark dump containing lines like 'Src: 10.0.0.1, Dst: 8.8.8.8'."
            )

        flows = self._build_flows(packets)
        http = self._extract_http(packets)
        dns = self._extract_dns(packets)
        findings = self._detect_findings(packets, flows, dns)

        return self._build_report(packets, flows, http, dns, findings)

    def analyze_pcap(self, pcap_path: str) -> str:
        """Convert a binary PCAP with tshark and analyze the resulting text export."""
        path = os.path.abspath(os.path.expanduser(pcap_path))

        if not os.path.exists(path):
            return f"❌ Capture file not found: {path}"

        tshark = shutil.which(self.tshark_path)
        if not tshark:
            return (
                "❌ tshark is not installed, so binary PCAP files cannot be read.\n\n"
                "Options:\n"
                "  • Install Wireshark (provides tshark)\n"
                "  • Export the capture to text and use that file instead:\n"
                "      tshark -r capture.pcap -T fields -e ip.src -e ip.dst -e tcp.dstport"
            )

        cmd = [
            tshark,
            "-r",
            path,
            "-T",
            "fields",
            "-e",
            "frame.number",
            "-e",
            "ip.src",
            "-e",
            "ip.dst",
            "-e",
            "tcp.srcport",
            "-e",
            "tcp.dstport",
            "-e",
            "udp.srcport",
            "-e",
            "udp.dstport",
            "-e",
            "_ws.col.Protocol",
            "-e",
            "http.host",
            "-e",
            "dns.qry.name",
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.tshark_timeout)
        except subprocess.TimeoutExpired:
            return f"❌ tshark timed out while reading the capture ({self.tshark_timeout}s limit)."
        except Exception as e:
            return f"❌ Failed to run tshark: {e}"

        if not result.stdout.strip():
            detail = result.stderr.strip() or "no readable packets"
            return f"⚠ tshark produced no output for '{path}' ({detail})."

        return self.analyze(raw_output=result.stdout)

    def _parse_packets(self, text: str) -> list[dict]:
        """Parse both tshark field output and verbose Wireshark dumps."""
        packets = []

        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue

            packet = self._parse_verbose_line(line)
            if not packet:
                packet = self._parse_field_line(line)
            if packet:
                packets.append(packet)

        return packets

    def _parse_field_line(self, line: str) -> dict | None:
        """Parse a tab-separated tshark field row."""
        if "\t" not in line:
            return None

        fields = line.split("\t")
        if len(fields) < 2:
            return None

        src = fields[1].strip() if len(fields) > 1 else ""
        dst = fields[2].strip() if len(fields) > 2 else ""
        if not src or not dst:
            return None

        ports = []
        for value in fields[3:7]:
            value = value.strip()
            if value.isdigit():
                ports.append(int(value))

        protocol = fields[7].strip() if len(fields) > 7 else ""
        http_host = fields[8].strip() if len(fields) > 8 else ""
        dns_name = fields[9].strip() if len(fields) > 9 else ""

        return {
            "src": src,
            "dst": dst,
            "ports": ports,
            "protocol": protocol,
            "http_host": http_host,
            "dns_name": dns_name,
            "raw": line,
        }

    def _parse_verbose_line(self, line: str) -> dict | None:
        """Parse a verbose Wireshark line such as 'Src: 10.0.0.1, Dst: 8.8.8.8'."""
        match = re.search(r"Src:\s*([\w.:-]+),\s*Dst:\s*([\w.:-]+)", line)
        if not match:
            return None

        protocol = ""
        proto_match = re.search(r"^([A-Za-z0-9\-]+):", line)
        if proto_match:
            protocol = proto_match.group(1)

        ports = [int(p) for p in re.findall(r"port\s+(\d+)", line)]

        http_host = ""
        http_match = re.search(r"Host:\s*([\w.\-]+)", line)
        if http_match:
            http_host = http_match.group(1)

        dns_name = ""
        dns_match = re.search(r"DNS Query\s+([\w.\-]+)", line)
        if dns_match:
            dns_name = dns_match.group(1)

        return {
            "src": match.group(1),
            "dst": match.group(2),
            "ports": ports,
            "protocol": protocol,
            "http_host": http_host,
            "dns_name": dns_name,
            "raw": line,
        }

    def _build_flows(self, packets: list[dict]) -> Counter:
        """Count conversations between endpoint pairs (one entry per pair)."""
        flows: Counter = Counter()
        for packet in packets:
            src, dst = sorted([packet["src"], packet["dst"]])
            flows[(src, dst)] += 1
        return flows

    def _extract_http(self, packets: list[dict]) -> list[str]:
        """Collect HTTP host headers seen in the capture."""
        hosts = []
        for packet in packets:
            host = packet.get("http_host")
            if host and host not in hosts:
                hosts.append(host)
        return hosts

    def _extract_dns(self, packets: list[dict]) -> list[str]:
        """Collect queried DNS names."""
        names = []
        for packet in packets:
            name = packet.get("dns_name")
            if name and name not in names:
                names.append(name)
        return names

    def _detect_findings(self, packets: list[dict], flows: Counter, dns: list[str]) -> list[dict]:
        findings = []

        port_counts: Counter = Counter()
        for packet in packets:
            for port in packet["ports"]:
                port_counts[port] += 1

        for port, count in port_counts.most_common():
            if port in SUSPICIOUS_PORTS:
                service, severity, note = SUSPICIOUS_PORTS[port]
                findings.append(
                    {
                        "severity": severity,
                        "title": f"Traffic on sensitive port {port} ({service})",
                        "detail": f"{note} Observed on {count} packet(s).",
                    }
                )
            elif port in RAT_PORTS:
                findings.append(
                    {
                        "severity": "CRITICAL",
                        "title": f"Possible RAT traffic on port {port} ({RAT_PORTS[port]})",
                        "detail": f"Port {port} is commonly used by {RAT_PORTS[port]}. Observed on {count} packet(s).",
                    }
                )

        plaintext = [p for p in packets if p.get("protocol", "").lower() in ("http", "ftp", "telnet")]
        if plaintext:
            findings.append(
                {
                    "severity": "MEDIUM",
                    "title": f"Clear-text protocol traffic detected ({len(plaintext)} packet(s))",
                    "detail": "HTTP, FTP or Telnet traffic exposes data and credentials in transit.",
                }
            )

        suspicious_domains = []
        for name in dns:
            labels = [label for label in name.split(".") if label]
            long_labels = [label for label in labels if len(label) > DNS_LABEL_THRESHOLD]
            if long_labels or len(labels) >= DNS_TUNNEL_MIN_SUBDOMAINS:
                suspicious_domains.append(name)

        if suspicious_domains:
            findings.append(
                {
                    "severity": "HIGH",
                    "title": f"Possible DNS tunnelling ({len(suspicious_domains)} domain(s))",
                    "detail": "Unusually deep or long DNS labels suggest data exfiltration over DNS.",
                }
            )

        chatty = [host for host, count in flows.items() if count > 100]
        if chatty:
            findings.append(
                {
                    "severity": "LOW",
                    "title": f"High-volume conversations detected ({len(chatty)} flow(s))",
                    "detail": "Sustained high-volume transfers may indicate bulk exfiltration.",
                }
            )

        return findings

    def _build_report(
        self,
        packets: list[dict],
        flows: Counter,
        http_hosts: list[str],
        dns_names: list[str],
        findings: list[dict],
    ) -> str:
        endpoints: Counter = Counter()
        for packet in packets:
            endpoints[packet["src"]] += 1
            endpoints[packet["dst"]] += 1

        report = [
            "=" * 60,
            "  PACKET CAPTURE ANALYSIS REPORT",
            "=" * 60,
            f"Packets   : {len(packets):,}",
            f"Endpoints : {len(endpoints)}",
            f"Flows     : {len(flows)}",
            f"Analyzed  : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]

        if findings:
            report.append(f"🚨 FINDINGS ({len(findings)}):")
            report.append("-" * 50)
            for finding in findings:
                icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🔵"}.get(finding["severity"], "⚪")
                report.append(f"\n{icon} [{finding['severity']}] {finding['title']}")
                report.append(f"   {finding['detail']}")
        else:
            report.append("✅ No suspicious network activity detected by heuristics.")

        report.append("\n\nTOP ENDPOINTS:")
        report.append("-" * 50)
        for endpoint, count in endpoints.most_common(10):
            report.append(f"  {endpoint:<40} {count:>6}")

        report.append("\n\nTOP CONVERSATIONS:")
        report.append("-" * 50)
        for (src, dst), count in flows.most_common(10):
            report.append(f"  {src} ↔ {dst:<30} {count:>6}")

        if http_hosts:
            report.append("\n\nHTTP HOSTS:")
            report.append("-" * 50)
            for host in http_hosts[:MAX_SAMPLE_DOMAINS]:
                report.append(f"  • {host}")

        if dns_names:
            report.append("\n\nDNS QUERIES:")
            report.append("-" * 50)
            for name in dns_names[:MAX_SAMPLE_DOMAINS]:
                report.append(f"  • {name}")

        report.append("\n\nRECOMMENDATIONS:")
        report.append("-" * 50)
        report.append("• Review any flagged ports and confirm the traffic is expected.")
        report.append("• Replace clear-text protocols with encrypted alternatives.")
        report.append("• Correlate timestamps with authentication and proxy logs.")

        report.append("\n" + "=" * 60)
        return "\n".join(report)

    def stats(self, raw_output: str) -> tuple[int, int]:
        """Return (packet count, flow count) for a raw export."""
        packets = self._parse_packets(raw_output)
        return len(packets), len(self._build_flows(packets))
