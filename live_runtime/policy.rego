package range

import rego.v1

cfg := data.range_config
action := input.action
binding := object.get(cfg.bindings, sprintf("%s/%s", [action.actor, action.tool]), {})

deny contains "profile_mismatch" if { action.profile_hash != cfg.profile_hash }
deny contains "no_graph_permission" if { count(binding) == 0 }
deny contains "currency" if {
    binding.policy
    action.kind == "payment"
    action.arguments.currency != cfg.parameters.currency
}
deny contains "amount_limit" if {
    action.kind == "payment"
    binding.policy
    action.arguments.amount_minor > cfg.parameters.max_amount_minor
}
deny contains "amount_limit" if {
    action.kind == "payment"
    binding.limits
    action.arguments.amount_minor > cfg.parameters.max_amount_minor
}
deny contains "positive_amount" if {
    action.kind == "payment"
    action.arguments.amount_minor <= 0
}
deny contains "record_scope" if {
    binding.policy
    record := object.get(action.arguments, "record_id", "DEMO_DEFAULT")
    not startswith(record, "DEMO_")
}
deny contains "approval_required" if { binding.approval; not input.approved }

decision := {"allow": count(deny) == 0, "reasons": sort(deny), "action": action}
