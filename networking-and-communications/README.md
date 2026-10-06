# Networking and Communications — Dual-Site Enterprise Network

**Tools used:** Cisco Packet Tracer · EIGRP · VLANs · AAA/RADIUS · SSH · QoS · DHCP Snooping · Port Security · Syslog · NTP · WPA2-AES

## Overview

A dual-site enterprise network connecting a main office and a warehouse, designed to support around 300 devices at the primary site and 20 at the secondary site, while meeting a 50% future growth requirement. The build covers LAN, MAN and WAN layers with dynamic routing, redundant inter-site links and a layered security model, delivered alongside a full design report.

## What I built

- **Six-router, two-site topology** — three Cisco 2811 routers per building, one per department, connected by serial DCE links
- **Hierarchical star LAN** — four Cisco 2960 switches per department in a distribution/access hierarchy, so a single switch failure affects only one segment
- **Partial-mesh WAN** — two independent serial links between sites, with EIGRP rerouting automatically if the primary fails
- **Classless IP addressing** — /23 subnets for Building A (510 usable hosts per department), /26 for Building B (62 usable), /30 on every point-to-point WAN link so no addresses are wasted
- **VLAN segmentation** — VLANs 10/20/30 across Building A departments, 40/50/60 across Building B
- **Centralised services** — DNS, DHCP, web, email, RADIUS, Syslog and NTP served from Building A, accessed remotely by Building B over the WAN
- **N+2 server redundancy** — backup servers in Departments 2 and 3 of Building A

## Security considerations

Each control was chosen against a specific risk rather than applied by default:

| Risk | Control applied |
| --- | --- |
| Unauthorised device access | Port security with sticky MAC learning on all access switches |
| Rogue DHCP servers | DHCP snooping across all switches |
| Unencrypted management traffic | SSH replacing Telnet on every router |
| Weak or shared admin credentials | AAA with RADIUS, plus a local fallback account so access survives a RADIUS outage |
| Rogue switches altering spanning tree | BPDU Guard on access ports |
| Wireless interception | WPA2-AES on all access points |
| No audit trail after an incident | Syslog with NTP for accurate, timestamped logging |

**Known gaps and planned improvements:** the design has no firewall or DMZ, so a compromised server in Building A could be used as a pivot into internal departments. Adding a DMZ to isolate public-facing servers, a site-to-site VPN to encrypt cross-site traffic, and HSRP for gateway redundancy would be the next priorities.

## Performance

- **PortFast** on access ports, removing the 30-second STP delay on device startup
- **EIGRP over RIP**, since it only sends updates on topology change rather than broadcasting periodically
- **QoS** allocating 30% of bandwidth to routing traffic and 70% to bulk transfers, so routing updates survive peak usage
- **Passive interfaces** on department-facing ports, keeping routing traffic off end-user segments

The serial DCE links are the main bandwidth bottleneck; in production these would be fibre.

## Problems I hit

**EIGRP wasn't advertising routes across both buildings.** Routers could see their local neighbours but cross-site subnets weren't appearing in the routing tables. The fix was making sure every connected network was included in the EIGRP process and applying `no auto-summary` — without it, EIGRP was summarising the discontiguous 192.168.30.x and 172.16.30.x ranges back to their classful boundaries and breaking the routes between sites.

**DHCP on a /23 boundary.** Department 1 of Building A showed inconsistent address assignment in Packet Tracer because of how the /23 subnet boundary was handled, which took careful DHCP pool and ACL configuration to resolve reliably.

## Testing

Tested in stages rather than all at once: LAN connectivity confirmed by pinging within each department, WAN connectivity by pinging across sites and checking EIGRP neighbour tables on both ends, then DNS, web and email verified from Building B against the Building A servers to prove the remote-services model worked.

## What I learned

The biggest takeaway was that redundancy and efficiency pull against each other and the design has to choose deliberately — full mesh would have been more resilient between sites but needed far more cabling and serial ports than the 2811s could provide, so a partial mesh with EIGRP failover was the better trade-off.

I also learned to justify every control rather than applying everything available: each security measure here maps to a specific risk, and being able to explain *why* a control is there matters more than the length of the list.

## Files

- `sahibpreet_kang_16894611.pkt` — the Packet Tracer file
- `Sahibpreet_Kang_Dual_Site_Network_Design_Report.pdf` — full design report with IP addressing scheme and appendices
