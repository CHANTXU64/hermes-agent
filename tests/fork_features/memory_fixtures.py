"""Give unrelated memory regression fixtures explicit, test-only audit evidence."""


def audited_args(args):
    if args.get("operations"):
        return {**args, "operations": [audited_args(op) for op in args["operations"]]}
    defaults = {"reason": "Exercise memory regression", "evidence": "Verified test fixture"}
    if args.get("action") == "remove":
        defaults["deletion_type"] = "safe"
    return {**defaults, **args}
