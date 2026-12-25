from evals import contract


async def test_every_contract_task_passes(server_url, leave_no_users):
    results = [result async for result in contract.run(server_url)]
    assert len(results) >= 15
    assert {name: problem for name, problem, _ in results if problem} == {}
