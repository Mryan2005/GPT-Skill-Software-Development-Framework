"""Read JUnit outcomes and identify unambiguous assertion failures for repair checks."""

from xml.etree import ElementTree


def local_name(element):
    return element.tag.rsplit("}", 1)[-1]


def case_status(case, children):
    status = case.get("status", "").strip().lower()
    result = case.get("result", "").strip().lower()
    attributes = {status, result}
    if children & {"failure", "error"} or attributes & {"fail", "failed", "failure", "error"}:
        return "failed"
    if "skipped" in children or attributes & {"notrun", "not_run", "skipped", "disabled", "suppressed"}:
        return "skipped"
    if (status in {"", "run", "passed", "pass", "success"}
            and result in {"", "completed", "passed", "pass", "success"}):
        return "passed"
    return "unverified"


def read_results(report):
    root = ElementTree.fromstring(report)
    if local_name(root) not in {"testsuites", "testsuite"}:
        raise ValueError("expected a JUnit testsuite or testsuites report")
    results = {}
    assertion_failures = set()
    suite_failed = False
    for element in root.iter():
        tag = local_name(element)
        if tag in {"testsuite", "testsuites"}:
            suite_failed |= any(int(element.get(count, "0")) > 0 for count in ("failures", "errors"))
            continue
        if tag != "testcase" or not element.get("name"):
            continue

        name = element.get("name")
        namespace = element.get("classname")
        key = f"{namespace}#{name}" if namespace else name
        children = {local_name(child) for child in element}
        status = case_status(element, children)
        suite_failed |= status == "failed"
        if key in results:
            results[key] = "ambiguous"
            assertion_failures.discard(key)
            continue
        results[key] = status
        if "failure" in children and "error" not in children:
            assertion_failures.add(key)
    return results, suite_failed, sorted(assertion_failures)
