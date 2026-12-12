from datetime import date

import stats

D1, D2, D3 = date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 3)


def rows(day, adv, model, products):
    return [dict(date=day, advertiser_id=adv, model=model, product_id=p) for p in products]


def test_jaccard():
    assert stats.jaccard({1, 2}, {2, 3}) == 1 / 3
    assert stats.jaccard(set(), set()) == 1.0


def test_model_agreement_per_advertiser():
    data = rows(D1, "A", "top_ctr", "abc") + rows(D1, "A", "top_product", "bcd") + rows(D1, "B", "top_ctr", "x")
    out = stats.model_agreement(data, D1)
    by_adv = {x["advertiser_id"]: x for x in out["by_advertiser"]}
    assert by_adv["A"]["shared_products"] == 2 and by_adv["A"]["jaccard"] == 0.5
    assert by_adv["B"]["shared_products"] == 0


def test_daily_variation_ranks_the_advertiser_that_changes_most_first():
    stable = rows(D1, "S", "top_ctr", "ab") + rows(D2, "S", "top_ctr", "ab") + rows(D3, "S", "top_ctr", "ab")
    changing = rows(D1, "C", "top_ctr", "ab") + rows(D2, "C", "top_ctr", "cd") + rows(D3, "C", "top_ctr", "ab")
    out = stats.daily_variation(stable + changing)
    assert [x["advertiser_id"] for x in out] == ["C", "S"]
    assert out[0]["mean_daily_change"] == 1.0 and out[1]["mean_daily_change"] == 0.0
