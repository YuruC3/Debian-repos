#from nslookup import Nslookup
from typing import Optional, Annotated
import dns, dns.resolver

# https://www.codeunderscored.com/nslookup-python/

def ermWhatATheIpFromDomainYaCrazy(
    inpDomainNameOrSomething: Annotated[str, "Domain name to lookup IP for"]):
    #dns_query = Nslookup()
    """
    Tells you what IPv4 address/es a domain point to.
    Returns:
        dict: A dictionary with IP addresses associated with that domain.

    """

    # i = 0
    outDict = {} 

    #result = dns_query.dns_lookup("example.com")
    #result = Nslookup.dns_lookup(inpDomainNameOrSomething)
    try:
        result = dns.resolver.resolve(inpDomainNameOrSomething, 'A')
    except dns.resolver.NoAnswer:
        print("\nDNS ERROR")
        print(f"No answer from dns server when working on {inpDomainNameOrSomething}.\n")
        return 1
    except dns.resolver.NoNameservers:
        print("\nDNS ERROR")
        print(f"All nameservers failed to answer the query when working on {inpDomainNameOrSomething}.\n Fix your DNS servers.\n")
        return 1
    except dns.resolver.NXDOMAIN:
        print("\nDNS ERROR")
        print(f"The DNS query name does not exist for domain {inpDomainNameOrSomething}.\n")
        return 1
    except dns.resolver.LifetimeTimeout:
        print("\nDNS ERROR")
        print(f"The DNS querry got timed out.\nVerify that your Firewall of DNS AdBlock isn't blocking requests for that domain.\nFailed resolving {inpDomainNameOrSomething}\n")
        return 1
    for i, something in enumerate(result):
        outDict[i] = something.to_text()
        # i += 1

    return outDict

def ermWhatAAAATheIpFromDomainYaCrazy(inpDomainNameOrSomething: Annotated[str, "Domain name to lookup IP for"]):
    #dns_query = Nslookup()
    """
    Tells you what IPv6 address/es a domain point to.
    Returns:
        dict: A dictionary with IP addresses associated with that domain.

    """


    # i = 0
    outDict = {} 

    #result = dns_query.dns_lookup("example.com")
    #result = Nslookup.dns_lookup(inpDomainNameOrSomething)
    try:
        result = dns.resolver.resolve(inpDomainNameOrSomething, 'AAAA')
    except dns.resolver.NoAnswer:
        print("\nDNS ERROR")
        print("No answer from dns server.\n")
        return 1
    except dns.resolver.NoNameservers:
        print("\nDNS ERROR")
        print("All nameservers failed to answer the query.\n Fix your DNS servers.\n")
        return 1
    except dns.resolver.NXDOMAIN:
        print("\nDNS ERROR")
        print("The DNS query name does not exist.\n")
        return 1
    except dns.resolver.LifetimeTimeout:
        print("\nDNS ERROR")
        print("The DNS querry got timed out.\nVerify that your FW or PiHole isn't blocking requests for that domain.\n")
        return 1
    for i, something in enumerate(result):
        outDict[i] = something.to_text()
        # i += 1

    return outDict


def ipv4ToPTR(ipString: Annotated[str, "a string with an IPv4 address"]) -> str:
    """192.168.1.226 -> 226.1.168.192.in-addr.arpa (issue #16: octets must be
    reversed; the old code queried '<ip>.in-addr.arpa' verbatim, which can
    never return a PTR record, and momoid's helper referenced 'ipa')."""
    if not isinstance(ipString, str) or ipString.count(".") != 3:
        raise ValueError(f"not an IPv4 address: {ipString!r}")
    octets = ipString.split(".")
    octets.reverse()
    return ".".join(octets) + ".in-addr.arpa"


def ermWhatPTRTheIpFromDomainYaCrazy(inpIpAddressOrSomething: Annotated[str, "IP address to lookup domain for"]):
    #dns_query = Nslookup()
    """
    Tells you what hostname an IPv4 address points to.
    Returns:
        dict: A dictionary with hostnames associated with that address.

    """

    whatToCheck = ipv4ToPTR(inpIpAddressOrSomething)


    # i = 0
    outDict = {}

    #result = dns_query.dns_lookup("example.com")
    #result = Nslookup.dns_lookup(inpDomainNameOrSomething)
    try:
        result = dns.resolver.resolve(whatToCheck, 'PTR')
    except dns.resolver.NoAnswer:
        print("\nDNS ERROR")
        print("No answer from dns server.\n")
        return 1
    except dns.resolver.NoNameservers:
        print("\nDNS ERROR")
        print("All nameservers failed to answer the query.\n Fix your DNS servers.\n")
        return 1
    except dns.resolver.NXDOMAIN:
        print("\nDNS ERROR")
        print("The DNS query name does not exist.\n")
        return 1
    except dns.resolver.LifetimeTimeout:
        print("\nDNS ERROR")
        print("The DNS querry got timed out.\nVerify that your FW or PiHole isn't blocking requests for that domain.\n")
        return 1
    for i, something in enumerate(result):
        outDict[i] = something.to_text()
        # i += 1

    return outDict



if __name__ == "__main__":
    print(ermWhatATheIpFromDomainYaCrazy("fubukus.net"))
    print(ermWhatAAAATheIpFromDomainYaCrazy("fubukus.net"))
    print(ermWhatPTRTheIpFromDomainYaCrazy("192.168.1.226"))
