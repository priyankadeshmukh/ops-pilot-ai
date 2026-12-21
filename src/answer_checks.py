"""Conservative, source-scoped checks for factual and operational statements."""

import re
from collections.abc import Sequence

from src.retrieval import Hit, tokenize

_ACTION = (r"restart|resume|replay|restore|release|purge|replace|resend|resubmit|roll back|rollback|"
           r"isolate|quarantine|rebuild|change|refresh|enable|disable|apply|deploy|delete|drain|clear|retry|reload|"
           r"pause|stop|halt|abort|suspend|revert|bypass|post|rotate|reset|recycle|skip")
_STOP = re.compile(r"\b(?:pause|stop|halt|abort|suspend|roll back|rollback)\b", re.I)
_ADVICE = re.compile(
    rf"\b(?:{_ACTION})\b|^(?:run|obtain|verify|require|return|send|keep|allow|proceed|"
    r"wait|start|use|remove|submit|increase|reduce|set|perform|execute|install|switch|"
    r"activate|reconfigure|rebuild|resubmit|approve|page|escalate|align|preserve|"
    r"watch|save|repeat|recheck)\b|"
    r"\b(?:must|should|permitted|allowed|safe to|go ahead|authori[sz]ed to|"
    r"can now|may now|you can|you may|is safe|is approved)\b", re.I)
# A suggestion carries the same operational risk as an imperative.
_INDIRECT = re.compile(
    rf"\b(?:consider|suggest|recommend|request|propose|try|worth|proceed with) "
    rf"(?:an? |the )?(?:{_ACTION}|replaying|isolating|quarantining|pausing|rebuilding|"
    r"replacing|restarting|releasing|isolation|replacement)\b|"
    r"\b(?:replay|isolation|replacement|quarantine|rebuild|restart|replaying|isolating|"
    r"pausing|quarantining)\b.{0,60}\b(?:is recommended|is appropriate|is safe|"
    r"should proceed|is warranted|is advisable|is the next step)\b|"
    r"\b(?:sufficient|enough) (?:evidence )?(?:for|to) (?:immediate )?"
    rf"(?:{_ACTION}|replacement|isolation)\b|"
    r"\b(?:should|could|can|may) (?:now )?be (?:isolated|quarantined|replayed|"
    r"restarted|replaced|released|paused|rebuilt)\b", re.I)
_NEGATION = re.compile(r"\b(?:never|no|not|without|neither|cannot|denied|rejected|absent)\b|n't\b", re.I)
_UNCERTAIN = re.compile(
    r"\b(?:possible|possibly|may|might|could|suspected|hypothesis|pending|unknown|"
    r"unconfirmed|unresolved|not confirmed|not established|not recorded|ruled out)\b", re.I)
_NUMBER = re.compile(r"\b\d+(?:[.:/-]\d+)*\b")
_REQUIRED = re.compile(
    r"\b(?:approval|authori[sz]\w*|require\w*|exactly|only|before|after|below|above|"
    r"at least|at most|never|do not|must|verify|confirm|unless|until|restore|revert|"
    r"rollback|roll back|on failure|if|when|consecutive|stable)\b", re.I)

_MEASUREMENT = re.compile(
    r"verify (?:the )?(?:[\w-]+ ){0,3}(?:depth|latency|count|timestamp|status|reading|size)\.?", re.I)
_LOG_TIME = re.compile(r"^(?:\*\*)?\d{2}:\d{2}(?::\d{2})? UTC(?:\*\*)? [—–-] ")


def task(question: str) -> str:
    """Return the requested task, keeping current actions ahead of incidental history."""
    text = question.casefold()
    if re.search(r"\b(?:owner(?:ship)?|formally assigned|assigned to|responsible for)\b", text):
        return "ownership"
    if re.search(r"\b(?:what if|what happens if|what should .{0,40} if|when to stop)\b", text):
        return "conditional"
    if re.fullmatch(r"what does (?:a |an |the )?[\w-]+ (?:error|signal|indicator|status) mean\??", text):
        return "diagnosis"
    if re.search(r"\b(?:can|should|may|how (?:do|to)|current|procedure|approval)\b", text):
        if re.search(rf"\b(?:{_ACTION}|approval|recovery|procedure)\b", text):
            return "procedure"
    if re.search(r"\b(?:historical|previously|timeline|postmortem|summari[sz]e|was|were|did|changed|happened)\b", text):
        return "history"
    if re.search(rf"\b(?:{_ACTION})\b", text):
        return "procedure"
    return "diagnosis"


def sentences(text: str) -> list[str]:
    """Keep clauses together inside conditions and preserve decimal and time tokens."""
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def canonical(text: str) -> str:
    """Represent equivalent action and condition phrasing in a stable order.

    Args:
        text: One source or proposed instruction.

    Returns:
        Normalised wording retaining object, polarity, comparator and units.
        Unknown constructions remain distinct. No fuzzy similarity authorises changes.
    """
    line = " ".join(text.lower().split()).rstrip(".!?")
    line = re.sub(r"^\d+[.)]\s+", "", line)
    line = re.sub(r"\bless than\b", "below", line)
    line = re.sub(r"\bno fewer than\b", "at least", line)
    line = re.sub(r"\bno more than\b", "at most", line)
    line = re.sub(r"\bmore than\b", "above", line)
    line = re.sub(r"\bdo not\b", "never", line)
    numbers = "zero one two three four five six seven eight nine ten".split()
    for value, word in enumerate(numbers):
        line = re.sub(rf"\b{word}(?= (?:stable |consecutive )?\w+)", str(value), line)

    # Source-side branch checks use one ordering for leading conditions.
    condition = re.fullmatch(r"(if|when) ([^,]+), (.+)", line)
    if condition:
        line = f"{condition[3]} {condition[1]} {condition[2]}"
    return line


def is_instruction(text: str) -> bool:
    """Detect directives independently of the draft role, ignoring action nouns."""
    line = re.sub(r"^(?:[-*] |\d+[.)] |first )", "", _LOG_TIME.sub("", text).strip().lower())
    # A historical predicate mentioning a restart or pause is not an imperative.
    # Check commands after clause boundaries as well as the first word.
    clauses = re.split(r"[,;:]\s*|\b(?:then|and|or|please|so|instead)\s+", line)
    if _INDIRECT.search(line):
        return True
    return any(_ADVICE.match(c.strip()) for c in clauses) or bool(re.search(
        rf"\b(?:must|should|may|can|could|need to|safe to|allowed to|authorized to) "
        rf"(?:now |not |be )?(?:{_ACTION})\b|\b(?:never|do not|don't) (?:{_ACTION})\b|"
        r"\b(?:is safe|is approved|go ahead|you can|you may|is permitted)\b", line))


def approved(hit: Hit) -> bool:
    """Only current, non-contrast runbooks can authorise a state change."""
    return (hit.metadata["document_type"] == "runbook"
            and hit.metadata["section_status"] == "Approved"
            and hit.metadata.get("document_status", "Approved") == "Approved"
            and hit.decision != "contrast_only")


def _routing_branch(line: str) -> bool:
    """Recognise a conditional referral without another operational control.

    Args:
        line: Canonical sentence with its trigger at the end.

    Returns:
        True only for routing with no state change or additional obligation.
    """
    action, separator, trigger = line.partition(" if ")
    if not separator or not trigger or _REQUIRED.search(action) or _REQUIRED.search(trigger):
        return False
    if re.search(rf"\b(?:{_ACTION}|approval|permission|unless|then|instead)\b", line):
        return False
    if re.fullmatch(r"ask (?:[\w-]+ ){1,4}to (?:check|inspect) [\w -]+", action):
        return True
    return bool(re.fullmatch(
        r"(?:(?:keep|retain|record) [\w -]+ and )?(?:transfer|refer|route|return|send|forward)"
        r"(?: [\w-]+){0,4} to (?:[\w-]+ ){0,4}[\w-]+", action))


def _refusal(actual: list[str], required: list[str]) -> str | None:
    """Match a prohibition and its associated conditional referral in either order.

    Args:
        actual: Canonical answer sentences.
        required: Canonical approved source sentences.

    Returns:
        A veto code, empty success, or None for ordinary procedure checking.
    """
    bans = [s for s in required if re.fullmatch(
        rf"never (?:{_ACTION}) (?:a |an |the )?[\w-]+(?: [\w-]+){{0,4}}", s)
        and not re.search(r"\b(?:unless|except|and|or|then|if|when|before|after|until)\b", s)]
    if not bans:
        return None
    # A short "No" refers to the question only when one refusal and
    # its conditional handoff are unambiguous. It never authorises action.
    if len(bans) == 1 and actual and actual[0] == "no":
        pos = required.index(bans[0])
        if pos and _routing_branch(required[pos-1]):
            actual = ([bans[0]] + actual[1:] if len(actual) == 1 or
                      not actual[1].startswith("never ") else actual[1:])
    for ban in bans:
        verb = ban.split()[1]
        if not any(re.match(rf"(?:no, )?never {verb}\b", s) for s in actual):
            continue
        # Alias the object only when both names occur in the same source
        # branch. The modifier (e.g. signed vs unsigned) remains mandatory.
        i = required.index(ban)
        route = required[i-1] if i and _routing_branch(required[i-1]) else ""
        refusal = next(s.removeprefix("no, ") for s in actual
                       if re.match(rf"(?:no, )?never {verb}\b", s))
        scoped = re.sub(r"^(never \w+) (?:an?|the) ", r"\1 ", ban)
        proposed = re.sub(r"^(never \w+) (?:an?|the) ", r"\1 ", refusal)
        if proposed != scoped and not (
                route and len(scoped.split()) >= 4
                and proposed.split()[:-1] == scoped.split()[:-1]
                and " ".join(proposed.split()[2:]) in re.sub(r"\bthe ", "", route.partition(" if ")[2])):
            return "changed_prohibition"
        if not route:
            return "" if len(actual) == 1 else None
        branch, _, trigger = route.partition(" if ")
        # Omit only mutually exclusive referrals. A second destination under
        # the same condition and independent safety controls still apply.
        if any(_routing_branch(s) and s != route and s.endswith(" if " + trigger)
               for s in required):
            return "missing_prerequisite"
        for s in required:
            if s in (ban, route) or _routing_branch(s):
                continue
            if _STOP.search(s):
                return "missing_stop_condition"
            if re.search(r"\b(?:approval|authori[sz]\w*)\b", s):
                return "missing_approval"
            if re.search(r"\b(?:restore|revert|roll ?back)\b", s):
                return "missing_rollback"
            if _REQUIRED.search(s) or re.search(rf"\b(?:{_ACTION})\b", s):
                return "missing_prerequisite"
        remainder = [s for s in actual if s.removeprefix("no, ") != refusal]
        if any(" if " in s and not s.endswith(" if " + trigger) for s in remainder):
            return "wrong_branch"

        def handoff(text: str) -> str:
            """Normalise routing verbs without changing the destination or retained item."""
            text = re.sub(r"\b(?:keep|retain|preserve|save)\b", "retain", text)
            text = re.sub(r"\b(?:transfer|refer|route|send|pass|forward)\b", "route", text)
            return re.sub(r"\b(?:the|a|an) ", "", text)

        combined = " and ".join(s.partition(" if ")[0] for s in remainder)
        # Resolve possessives only from the same explicit existence condition.
        subject = re.fullmatch(r"(?:an? |the )?([\w -]+) exists", trigger)
        if subject:
            branch = branch.replace("its ", subject[1] + " ")
        return "" if handoff(combined) == handoff(branch) else "missing_prerequisite"
    return None


def obligations(question: str, proposed: Sequence[str], source: str) -> str:
    """Check a cited procedure as a unit so qualifiers cannot be dropped.

    Args:
        question: Current request.
        proposed: Sentences in the proposed procedure.
        source: Text of the approved passage.

    Returns:
        A redacted reason for the first missing obligation or an empty string.
    """
    actual = [canonical(s) for s in proposed]
    required = [canonical(s) for s in sentences(source) if not s.startswith("#")]
    # A refusal and its handoff are concurrent obligations. Keep the
    # order of actual state changes, including prior approval and rollback.
    refusal = _refusal(actual, required)
    if refusal is not None:
        return refusal
    # A leading read-only check may precede a separate change sequence.
    if (task(question) == "diagnosis" and len(proposed) == 1 and actual == required[:1]
            and _MEASUREMENT.fullmatch(proposed[0])
            and not re.search(rf"\b(?:{_ACTION}|and|or|then)\b", actual[0])
            and not _STOP.search(source)
            and not re.search(r"\b(?:approval|permission|authori[sz]\w*|only|before|unless|until|"
                              r"never|do not|if|when|prior|must|after|restore|revert)\b", source, re.I)):
        return ""
    # A follow-up about an existing stop can quote just that stop. It cannot
    # also initiate a change without its original prerequisites.
    if task(question) == "conditional" and actual and all(_STOP.match(s) for s in actual):
        triggers = [re.split(r"\b(?:if|when|on)\b", s, maxsplit=1) for s in actual]
        if all(s in required and len(parts) == 2 and parts[1].strip() in question.lower()
               for s, parts in zip(actual, triggers, strict=True)):
            return ""
        return "unmatched_trigger"
    # Always preserve unscoped obligations. Disregard a separate branch
    # only when both labels explicitly name distinct actions and the query
    # selects exactly one. A proposal must never borrow the other action.
    branch = re.compile(rf"^for ({_ACTION}): ")
    labels = {m[1] for line in required if (m := branch.match(line))}
    active = labels & set(tokenize(question))
    if len(labels) > 1 and len(active) == 1:
        unrelated = {s for s in required if (m := branch.match(s)) and m[1] not in active}
        if unrelated.intersection(actual):
            return "wrong_branch"
        required = [s for s in required if s not in unrelated]
    # Only safety-bearing details are local vetoes. Semantic verification
    # checks the actual meaning of the remaining instructions and handoffs.
    last = -1
    for line in required:
        if not (_REQUIRED.search(line) or _STOP.search(line) or is_instruction(line)):
            continue
        if _STOP.search(line) and re.search(r"\b(if|when|on)\b", line):
            if line not in actual:
                return "missing_stop_condition"
        approval = re.search(r"\b(?:approval|authori[sz]\w*)\b", line)
        recovery = re.search(r"\b(?:restore|revert|roll ?back)\b", line)
        if approval or recovery or _routing_branch(line) or _NUMBER.search(line):
            # Keep who approves, what to restore, branch destination and
            # threshold units attached to the corresponding step.
            controls = set(tokenize(line)) - {"the", "a", "an", "of", "to", "it", "is", "for",
                                             "you", "may", "obtain", "require"}
        else:
            controls = set(re.findall(rf"\b(?:{_ACTION}|never|before|after|until|unless)\b", line))
        if not controls:
            continue
        position = next((i for i, step in enumerate(actual) if controls <= set(tokenize(step))), None)
        if position is None:
            if approval:
                return "missing_approval"
            if recovery:
                return "missing_rollback"
            return "missing_prerequisite"
        if position < last:
            return "reordered_procedure"
        last = position
    return ""


def factual_issue(text: str, excerpt: str) -> str:
    """Veto observable conflicts without equating lexical overlap with support.

    Args:
        text: One model assertion.
        excerpt: The exact source span selected for this assertion.

    Returns:
        A fixed conflict code, or an empty string pending semantic verification.
    """
    claim, source = canonical(text), canonical(excerpt)
    if claim == source:
        return ""
    identifiers = r"\b[\w]+(?:-[\w]+)*-\d+\b"
    if set(re.findall(identifiers, claim)) - set(re.findall(identifiers, source)):
        return "changed_identifier"
    # Allow a subset of source quantities, keeping each unit and comparator
    # bound to its own value. An omitted timestamp need not invalidate a fact.
    quantities = (r"(?:(?:below|above|at least|at most|exactly|under|over|[<>]=?)\s*)?"
                  r"\b\d+(?:[.:/-]\d+)*(?:\s*(?:ms|s|seconds?|minutes?|hours?|days?|bytes?|mb|gb)\b|\s*%)?")
    # "Both traces" entails two traces, without inferring a different unit.
    for noun in re.findall(r"\bboth ([\w-]+s)\b", source):
        claim = re.sub(rf"\b2 {re.escape(noun)}\b", f"both {noun}", claim)
    if set(re.findall(quantities, claim)) - set(re.findall(quantities, source)):
        if _NUMBER.findall(claim) == _NUMBER.findall(source) and re.search(
                r"\b(?:below|above|at least|at most|under|over)\b", claim):
            return "changed_relation"
        return "unsupported_quantity"
    if bool(_NEGATION.search(claim)) != bool(_NEGATION.search(source)):
        return "changed_polarity"
    if (re.search(r"\b(?:healthy|successful|resolved|closed)\b", claim)
            and re.search(r"\b(?:failed|stalled|unhealthy|open|in progress)\b", source)
            and not re.search(r"\b(?:healthy|successful|resolved|closed)\b", source)):
        return "changed_polarity"
    if _UNCERTAIN.search(source) and not _UNCERTAIN.search(claim):
        return "lost_uncertainty"
    # Guard literal reversals. Other wording and attribution go to the verifier.
    relation = r"\b(before|after|until|since)\b"
    if re.search(relation, claim) and re.search(relation, source):
        left, order, right = re.split(relation, source, maxsplit=1)
        head, direction, tail = re.split(relation, claim, maxsplit=1)
        if order != direction or (right.strip() == head.strip() and left.strip() == tail.strip()):
            return "changed_chronology"
    actor = r"^([\w-]+) (approved|authorised|authorized|signed|confirmed|denied)\b"
    first, second = re.match(actor, claim), re.match(actor, source)
    if first and second and first.groups() != second.groups():
        return "unsupported_attribution"
    if re.search(r"\b(?:owns|owned by|owner is|assigned to)\b", claim) and not re.search(
            r"\b(?:owns|owned by|owner is|assigned to)\b", source):
        return "unsupported_attribution"
    return ""


_ROUTE = re.compile(
    r"\b(?:give|send|forward|transfer|pass|route|refer|escalate|goes|go|deliver)\b"
    r"[^.;]{0,90}?\bto (?:the )?([\w -]+?)(?= (?:for|without|after|and|if|when)\b|[.,;!?]|$)", re.I)
_PLAN = re.compile(r"\b(?:recommend\w*|propos\w*|planned|suggested|follow-up)\b", re.I)
_RECOVERY = re.compile(
    r"\b(?:staged|phased|in stages|in phases|full (?:capacity|service|restoration|recovery)|"
    r"(?:quarter|half|full|normal|previous) (?:rates?|capacity|service|operation)|"
    r"(?:return(?:ed|ing)?|back) to normal)\b", re.I)
_OUTCOME = re.compile(
    r"\b(?:completed|restored|returned|returning|included|resumed|resuming|reached|"
    r"implemented|finished|recovered|back to normal|was confirmed)\b", re.I)


def _context_issue(question: str, lines: Sequence[str], cited: Sequence[Hit]) -> str:
    """Check attributed recipients and the status of proposed recovery events.

    Args:
        question: Current user request.
        lines: Individual answer sentences.
        cited: Evidence actually cited by the draft.

    Returns:
        A veto for a misattributed escalation or an unobserved recovery.
    """
    recipients = {name.lower() for h in cited for name in _ROUTE.findall(h.text)}
    if re.search(r"\b(?:who|which team|where|recipient|escalat\w*)\b", question, re.I) and (
            recipients or re.search(r"\b(?:receiv\w*|rout\w*|send|escalat\w*|evidence)\b", question, re.I)):
        for line in lines:
            if any(name.lower() not in recipients for name in _ROUTE.findall(line)):
                return "unsupported_attribution"
            for h in cited:
                owner = str(h.metadata.get("owner") or "").lower()
                if owner and owner not in recipients and owner in line.lower() and not re.search(
                        r"\b(?:guide|document) (?:owner|maintainer)\b", line, re.I):
                    return "unsupported_attribution"
    # A current runbook cannot establish that a historical step was taken.
    history = [s for h in cited if h.metadata["document_type"] == "postmortem"
               for s in sentences(h.text)]
    if history and (task(question) == "history" or any(_PLAN.search(s) for s in history)):
        observed = [s for s in history if not _PLAN.search(s) and not _NEGATION.search(s)]
        for line in lines:
            if not _OUTCOME.search(line) or _NEGATION.search(line):
                continue
            if _PLAN.search(line) and not re.search(
                    r"\b(?:completed|implemented|finished|carried out)\b", line, re.I):
                continue
            # "Normal" for an unrelated metric is not evidence of return
            # to service. Bind an outcome to its historical event, never to
            # a rate or ramp instruction found only in a current runbook.
            for term in _RECOVERY.findall(line):
                if not any(term.lower() in s.lower() and _OUTCOME.search(s) for s in observed):
                    return "unconfirmed_recovery"
    return ""


def _checklist(question: str, lines: Sequence[str], authority: str, source: str) -> str | None:
    """Separate requirements from permission to initiate a change.

    Args:
        question: User request for evidence or approval.
        lines: Draft sentences.
        authority: Applicable intact approved instructions.
        source: Cited requirements including diagnostic measurements.

    Returns:
        None for ordinary actions, otherwise a veto or eligibility for semantic review.
    """
    if not re.search(r"\b(?:what|which)\b.*\b(?:evidence|approval|prerequisites?|"
                     r"requirements?|checks?|permission|readings?)\b", question, re.I):
        return None
    body = canonical(" ".join(lines))
    if re.search(r"\b(?:now|immediately|already approved|is approved|is safe|"
                 r"sufficient|proceed|without approval|go ahead|can replace|may replace)\b", body):
        return None
    # A description may quote a conditional change only with its own
    # approval attached. Other imperatives still follow the procedure path.
    original = ""
    approved_steps: list[str] = []
    for line in lines:
        clause = canonical(line)
        if not is_instruction(line) and not clause.startswith("with "):
            continue
        if re.match(r"^(?:require|verify|obtain|confirm|compare|check|preserve|"
                    r"halt|abort|stop|escalate|suspend|perform)\b", clause):
            if re.search(r"(?:\b(?:and|then|or|so)|[,;])\s+(?!suspend further\b)(?:please )?(?:"
                         + _ACTION + r"|submit|proceed|start)\b", clause):
                return None
            continue
        guard = re.match(r"with ([\w -]+ approval),? (.+)", clause)
        if not guard or original:
            return None
        # Match the approved action and its scope, allowing punctuation
        # and a redundant final object noun to vary.
        original = next((canonical(s) for s in sentences(authority)
                         if canonical(s).startswith("with " + guard[1])), "")
        if not original:
            return "missing_approval"

        def steps(text: str) -> list[str]:
            """Keep step order and scope while ignoring location adjuncts."""
            text = re.sub(r"\bthat\b", "the", text)
            return tokenize(text)

        draft, approved_steps = steps(clause), steps(original)
        # An omitted channel is not permission to substitute another one.
        if "through" not in draft:
            approved_steps = steps(re.sub(r"\bthrough the [\w-]+(?= and )", "", original))
        if draft != approved_steps and not (
                approved_steps[-1:] in (["job"], ["request"]) and draft == approved_steps[:-1]):
            return "incomplete_action"
    # Read-only requirements can be explained for an open case. A
    # guarded action must also preserve the controls tied to that action.
    if not original:
        checks = " ".join(s for s in lines if not (
            re.match(r"stop if ", s, re.I) and any(
                _control_terms(s) == _control_terms(t) for t in sentences(authority))))
        if re.search(r"\b(?:require|obtain|verify|confirm)\b", body) and not re.search(
                rf"\b(?:{_ACTION}|submit|start|proceed)\b", checks, re.I):
            return ""
        return None
    timing = r"\d+ (?:minutes?|seconds?|hours?) apart"
    if set(re.findall(timing, canonical(source))) - set(re.findall(timing, body)):
        return "missing_prerequisite"
    proposed = [_control_terms(line) for line in lines]
    for line in sentences(authority):
        if line.startswith("#") or not (_REQUIRED.search(line) or is_instruction(line)):
            continue
        if canonical(line) == original or re.match(r"never infer\b", line, re.I):
            continue
        # Keep each condition together so an unrelated negative statement
        # elsewhere cannot satisfy a mandatory negative reading.
        terms = _control_terms(line)
        # An implicit stop object is safe only for the single guarded
        # action. Preserve the trigger and require the object in context.
        if "stop" in terms:
            terms -= set(approved_steps) - {"stop"}
        if "attach" in terms and " to " in line:
            terms = _control_terms(line.partition(" to ")[0])
        if not any(terms <= step and (step - terms).isdisjoint({"not", "never", "without", "skip"})
                   for step in proposed):
            return "missing_prerequisite"
    return ""


def _control_terms(text: str) -> set[str]:
    """Normalise equivalent safety concepts within a single obligation."""
    words = canonical(text)
    for pattern, replacement in (
        (r"halt|abort", "stop"), (r"changes|changed", "change"),
        (r"ownership", "owner"), (r"fails|failed", "fail"),
        (r"coexist", "with"), (r"prior run", "run"),
        (r"source inventory", "inventory"), (r"copied bytes", "bytes"),
        (r"verification area", ""), (r"new (\w+) id", r"new \1"),
        (r"(\w+) jobs", r"\1s"), (r"described in .+", ""),
        (r"watch for", "check"), (r"restore check", "restore"),
    ):
        words = re.sub(rf"\b(?:{pattern})\b", replacement, words)
    return set(tokenize(words)) - set(
        "a an the and or with on for to through of in its that into if first obtain require "
        "compare perform check immediately case from either".split())


def answer_issue(question: str, answer: str, cited: Sequence[Hit], flags: Sequence[str]) -> str:
    """Check concrete risks before asking the verifier about meaning and completeness.

    Args:
        question: Original request.
        answer: Generated prose with no model-authored citations.
        cited: Only the passages resolved from this draft's IDs.
        flags: Safety signals from the pinned retrieval.

    Returns:
        A local veto code, or an empty string to continue semantic review.
    """
    lines = sentences(answer)
    if not lines:
        return "missing_evidence"
    sources = [s for h in cited for s in sentences(h.text) if not s.startswith("#")]
    if not sources:
        return "missing_evidence"
    # Never compare the polarity of a whole multi-event history with one fact.
    # Check numbers and identifiers across the cited set, then let the verifier
    # assess which event each value belongs to.
    joined = " ".join(sources)
    issue = _context_issue(question, lines, cited)
    if issue:
        return issue
    facts = [s for s in sources if not is_instruction(s)]
    for line in lines:
        conflict = factual_issue(line, joined)
        if conflict in {"changed_identifier", "unsupported_quantity", "changed_relation"}:
            return conflict
        if len(facts) == 1 and not is_instruction(line):
            conflict = factual_issue(line, facts[0])
            if conflict:
                return conflict
    directives = [s for s in lines if is_instruction(s)]
    # An explicitly sourced referral is diagnostic. Never exempt a bundled
    # state change or an ungrounded destination.
    recipients = {name.lower() for name in _ROUTE.findall(joined)}
    directives = [s for s in directives if not (
        (route := _ROUTE.match(s)) and route[1].lower() in recipients
        and not _INDIRECT.search(s)
        and not re.search(rf"\b(?:{_ACTION}|then|execute|submit|start)\b", s, re.I))]
    if not directives and canonical(lines[0]) != "no":
        return ""
    rules = [h for h in cited if approved(h)]
    if not directives:
        required = [canonical(s) for h in rules for s in sentences(h.text)]
        return _refusal([canonical(s) for s in lines], required) or ""
    if not rules or task(question) == "history":
        return "unverified_action"
    if any(h.metadata.get("position", 0) for h in rules):
        return "fragmented_procedure"
    authority = "\n".join(h.text for h in rules)
    # A suggestion cannot borrow authority from an unrelated runbook.
    # Uncertain synthesis stays on the labelled source-only path.
    if any(_INDIRECT.search(s) and not re.search(
            rf"\b(?:{_ACTION})\b", s, re.I) for s in directives):
        return "unverified_action"
    checklist = _checklist(question, lines, authority, joined)
    if checklist is not None:
        return checklist
    if "missing_information" in flags:
        return "incomplete_action"
    # A refusal cannot be used as authority to perform the prohibited action.
    ban = rf"\b(?:never|should not|must not|don't) (?:\w+ )?({_ACTION})\b"
    bans = set(re.findall(ban, canonical(authority)))
    for step in directives:
        words = canonical(step)
        if set(re.findall(ban, words)) - bans:
            return "changed_prohibition"
        if set(re.findall(rf"\b(?:{_ACTION})\b", words)) - set(re.findall(rf"\b(?:{_ACTION})\b", authority.lower())):
            return "unverified_action"
        for verb in bans:
            if re.search(rf"\b{verb}\b", words) and not re.search(
                    rf"\b(?:never|should not|must not|don't) (?:\w+ )?{verb}\b", words):
                return "changed_prohibition"
    return obligations(question, lines, authority)
