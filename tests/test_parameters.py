import datetime

import pytest
from openfisca_core.errors import ParameterNotFoundError

from .cache import tax_benefit_system


def test_parameters():
    parameters = tax_benefit_system.parameters
    assert parameters is not None
    for year in range(2006, datetime.date.today().year + 1):
        parameters_at_instant = tax_benefit_system.get_parameters_at_instant(year)
        assert parameters_at_instant is not None


def test_csg_patrimoine_parameter_only_for_2025():
    def rates(year):
        return tax_benefit_system.parameters(f'{year}-01-01').taxation_capital.prelevements_sociaux.csg.taux_global

    assert rates(2025).revenus_du_patrimoine == 0.106
    assert rates(2025).produits_de_placement == 0.092
    with pytest.raises(ParameterNotFoundError):
        rates(2024).revenus_du_patrimoine
    with pytest.raises(ParameterNotFoundError):
        rates(2026).revenus_du_patrimoine
    assert rates(2026).produits_de_placement == 0.106
    assert rates(2026).produits_de_placement_alleges == 0.092
