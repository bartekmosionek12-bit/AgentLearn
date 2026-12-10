"""Generate a separate dedicated VPC proposal; never edit or deploy user HCL."""
import hashlib
import ipaddress

from pydantic import Field, model_validator

from adr.models import Strict, Id
from adr.terraform_fixes import literal, reference


class NetworkOptions(Strict):
    target: Id
    subnet_cidr: str = '10.72.0.0/24'
    allow_https_cidrs: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode='after')
    def cidrs(self):
        subnet = ipaddress.ip_network(self.subnet_cidr, strict=True)
        if subnet.version != 4 or not 16 <= subnet.prefixlen <= 26 or not any(subnet.subnet_of(ipaddress.ip_network(r)) for r in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']):
            raise ValueError('Dedicated RFC1918 subnet /16–/26 required')
        for value in self.allow_https_cidrs:
            net = ipaddress.ip_network(value, strict=True)
            if net.version != 4 or net.prefixlen == 0:
                raise ValueError('Explicit IPv4 HTTPS destinations required; no default route')
        return self


def generate_network(project, options):
    node = next((n for n in project.nodes if n.id == options.target and n.type == 'compute_unit'), None)
    if node is None or not node.tf_address:
        raise ValueError('Select a mapped Cloud Run compute resource')
    target = reference(node.tf_address, 'google_cloud_run_v2_service')
    suffix = hashlib.sha256(target.encode()).hexdigest()[:10]
    name, tag = 'am_net_' + suffix, 'am-egress-' + suffix
    code = f'''# Dedicated network proposal. Review plan, quotas and address overlap before deployment.
# Merge the separate Cloud Run instructions into its EXISTING resource; do not duplicate it.
resource "google_compute_network" "{name}" {{
  project                 = {target}.project
  name                    = "am-network-{suffix}"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"
}}

resource "google_compute_subnetwork" "{name}" {{
  project                  = {target}.project
  name                     = "am-subnet-{suffix}"
  region                   = {target}.location
  network                  = google_compute_network.{name}.id
  ip_cidr_range            = {literal(options.subnet_cidr)}
  private_ip_google_access = true
}}
'''
    # References to the existing service here would make a dependency cycle after merging
    # its VPC interface, so project/region are explicit input variables instead.
    code = code.replace(target + '.project', 'var.am_network_project').replace(target + '.location', 'var.am_network_region')
    code = 'variable "am_network_project" {\n  type = string\n}\n\nvariable "am_network_region" {\n  type = string\n}\n\n' + code
    for version, cidr in [('ipv4','0.0.0.0/0'),('ipv6','::/0')]:
        code += f'''
resource "google_compute_firewall" "{name}_deny_{version}" {{
  project            = var.am_network_project
  name               = "am-deny-{version}-{suffix}"
  network            = google_compute_network.{name}.name
  direction          = "EGRESS"
  priority           = 2000
  destination_ranges = [{literal(cidr)}]
  target_tags        = ["{tag}"]
  deny {{
    protocol = "all"
  }}
}}
'''
    if options.allow_https_cidrs:
        code += f'''
resource "google_compute_firewall" "{name}_https" {{
  project            = var.am_network_project
  name               = "am-https-{suffix}"
  network            = google_compute_network.{name}.name
  direction          = "EGRESS"
  priority           = 1000
  destination_ranges = {literal(sorted(set(options.allow_https_cidrs)))}
  target_tags        = ["{tag}"]
  allow {{
    protocol = "tcp"
    ports    = ["443"]
  }}
}}
'''
    snippet = f'''ingress = "INGRESS_TRAFFIC_INTERNAL_ONLY"
# Inside the existing template block, replace/merge vpc_access (do not duplicate template):
template {{
  vpc_access {{
    egress = "ALL_TRAFFIC"
    network_interfaces {{
      network    = google_compute_network.{name}.name
      subnetwork = google_compute_subnetwork.{name}.name
      tags       = ["{tag}"]
    }}
  }}
}}
'''
    return {'filename':'security_network.tf','code':code,'target':target,'merge_snippet':snippet,
            'instructions':[
                'Ustaw am_network_project i am_network_region zgodnie z istniejącą usługą; sprawdź kolizje CIDR i limity Direct VPC.',
                'Scal ingress i vpc_access z istniejącym zasobem, zachowując kontenery, tożsamość, wolumeny oraz wymagane tagi. Nie dodawaj drugiego zasobu ani drugiego template.',
                'Reguły dotyczą tylko tagowanej usługi w nowej sieci. Ingress INTERNAL_ONLY może odciąć klientów publicznych; zaplanuj testy i rollback.',
                'Pusta lista HTTPS blokuje egress objęty VPC. DNS/metadata i ruch poza zakresem firewall wymagają osobnego sprawdzenia; to nie DLP ani filtr domen.',
                'Brak automatycznej konfiguracji Cloud NAT, proxy lub DNS. Publiczne cele wymagają zaplanowanej drogi wyjściowej; allow nie tworzy routingu.',
                'Zapisz plik osobno, wykonaj fmt, validate, plan, testy aplikacji i ponowny import JSON. Platforma niczego nie wdraża.'
            ],'sources':['https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/cloud_run_v2_service',
                         'https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/compute_firewall'],
            'review_status':'ai_draft'}
