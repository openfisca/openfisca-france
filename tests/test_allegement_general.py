import pytest

from openfisca_france.scenarios import init_single_entity

from .cache import tax_benefit_system


PARTS_ALLEGEMENT_GENERAL = (
    'allegement_general_mmid_employeur',
    'allegement_general_vieillesse_employeur',
    'allegement_general_csa',
    'allegement_general_famille',
    'allegement_general_agirc_arrco',
    'allegement_general_ceg',
    'allegement_general_chomage',
    'allegement_general_fnal',
    'allegement_general_accident_du_travail',
    )


@pytest.mark.parametrize('multiplicateur_smic', [1, 1.5, 2, 2.5])
def test_somme_parts_allegement_general(multiplicateur_smic):
    period = '2026-01'
    parameters = tax_benefit_system.parameters(period)
    smic_mensuel = (
        parameters.prelevements_sociaux.reductions_cotisations_sociales.allegement_general.ensemble_des_entreprises.smic_reference
        * parameters.marche_travail.salaire_minimum.smic.nb_heures_travail_mensuel
        )
    scenario = tax_benefit_system.new_scenario()
    init_single_entity(
        scenario,
        period = period,
        parent1 = dict(
            salaire_de_base = smic_mensuel * multiplicateur_smic,
            effectif_entreprise = 15,
            categorie_salarie = 'prive_non_cadre',
            contrat_de_travail_debut = '2026-01-01',
            contrat_de_travail_fin = '2026-12-31',
            allegement_general_mode_recouvrement = 'anticipe',
            ),
        )
    simulation = scenario.new_simulation()

    allegement_general = simulation.calculate('allegement_general', period)[0]
    somme_parts = sum(
        simulation.calculate(variable, period)[0]
        for variable in PARTS_ALLEGEMENT_GENERAL
        )

    assert somme_parts == pytest.approx(allegement_general, abs = 0.05)
