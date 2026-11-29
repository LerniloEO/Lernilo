from collections import defaultdict

from ortools.sat.python import cp_model


def select_best_tags(
        sentence_tags_by_id: dict[str, set[str]],
        knows_tags: set[str],
        n: int,
        time_limit: float | None = None,
        num_workers: int = 8
):
    edge_to_sentence_ids: dict[frozenset[str], list[str]] = defaultdict(list)
    # Missing tags -> sentence IDs

    for sentence_id, tags in sentence_tags_by_id.items():
        missing_tags = frozenset(tags - knows_tags)
        if not missing_tags:
            continue

        if len(missing_tags) > n:
            # Sentence can't be unlocked
            continue

        edge_to_sentence_ids[missing_tags].append(sentence_id)

    if not edge_to_sentence_ids:
        return set(), set()

    candidate_tags = set().union(*edge_to_sentence_ids)

    model = cp_model.CpModel()

    tag_vars = {tag: model.new_bool_var(f"tag_{tag}") for tag in candidate_tags}

    edge_vars = {}

    for i, edge in enumerate(edge_to_sentence_ids):
        y = model.new_bool_var(f"sentence_{i}")
        edge_vars[edge] = y

        edge_tag_vars = [tag_vars[tag] for tag in edge]
        model.add_bool_and(edge_tag_vars).only_enforce_if(y)
        model.add_bool_or([~tag_vars[tag] for tag in edge] + [y])

    model.add(sum(tag_vars.values()) == n)

    # each tag must be in at least one sentence
    sentences_by_tag: dict[str, list] = defaultdict(list)
    for edge, y in edge_vars.items():
        for tag in edge:
            sentences_by_tag[tag].append(y)

    for tag, tag_var in tag_vars.items():
        model.add(tag_var <= sum(sentences_by_tag.get(tag, [])))

    model.maximize(sum(
        len(edge_to_sentence_ids[edge]) * edge_vars[edge]
        for edge in edge_vars
    ))

    solver = cp_model.CpSolver()
    solver.parameters.num_workers = num_workers
    if time_limit is not None:
        solver.parameters.max_time_in_seconds = time_limit

    status = solver.solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Could not find a feasible tag selection: {solver.status_name(status)}")

    selected_tags = {tag for tag, variable in tag_vars.items() if solver.boolean_value(variable)}

    unlocked_sentence_ids = {
        sentence_id
        for edge, sentence_ids in edge_to_sentence_ids.items()
        if all(tag in selected_tags for tag in edge)
        for sentence_id in sentence_ids
    }

    return selected_tags, unlocked_sentence_ids
