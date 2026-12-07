from numpy import floor, logical_not as not_

from openfisca_core.periods import Period

from openfisca_france.model.base import *
from openfisca_france.model.prestations.prestations_familiales.base_ressource import nb_enf
from openfisca_france.model.prelevements_obligatoires.prelevements_sociaux.contributions_sociales.base import montant_csg_crds_bareme


class ars(Variable):
    value_type = float
    entity = Famille
    label = 'Allocation de rentrée scolaire'
    reference = 'http://vosdroits.service-public.fr/particuliers/F1878.xhtml'
    definition_period = YEAR

    def formula(famille, period, parameters):
        '''
        Allocation de rentrée scolaire brute de CRDS
        '''
        janvier = period.first_month
        octobre = Period(('month', period.start.offset('first-of', 'year').offset(9, 'month'), 1))
        decembre = Period(('month', period.start.offset('first-of', 'year').offset(11, 'month'), 1))
        af_nbenf = famille('af_nbenf', octobre)
        base_ressources = famille('prestations_familiales_base_ressources', janvier)
        ars = parameters(octobre).prestations_sociales.prestations_familiales.education_presence_parentale.ars
        # TODO: convention sur la mensualisation

        bmaf = parameters(octobre).prestations_sociales.prestations_familiales.bmaf.bmaf

        # Condition sur l'âge
        # Art. R543-2 :
        # "Ouvre droit à l'allocation de rentrée scolaire chaque enfant à charge qui atteindra son sixième anniversaire avant le
        # 1er février de l'année suivant celle de la rentrée scolaire."
        # "L'allocation reste due, lors de chaque rentrée scolaire, pour tout enfant qui n'a pas atteint l'âge de dix-huit ans révolus au 15 septembre de l'année considérée."
        # "Le montant de l'allocation de rentrée scolaire est majoré, d'une part, lorsque l'enfant atteint ses onze ans, et, d'autre part, lorsque l'enfant atteint ses quinze ans, au cours de l'année civile de la rentrée scolaire."
        # Ce que l'on fait :
        #   - On donne éligibilité à l'ARS aux enfants à partir de ceux ayant 6 ans au 31/12. On n'ajoute pas ceux atteingant
        #     6 ans en janvier N+1 car normalement, n'entrent en CP que les enfants atteignant 6 ans l'année de la rentrée. D'ailleurs, le site de la Cnaf évoque l'âge de six ans au 31/12 : https://www.caf.fr/allocataires/droits-et-prestations/s-informer-sur-les-aides/enfance-et-jeunesse/l-allocation-de-rentree-scolaire-ars
        #   - Les majorations dépendent de l'âge au 31/12. Donc, au total, on détermine l'éligibilité des enfants à l'ARS et leur catégorie en termes de montant en fonction de leur âge en décembre.
        #   - Exception : la fin de l'éligibilité à l'ARS intervient après 17 ans, lorsque cet âge est dépassé non pas au 31/12, mais au 15/09 de l'année de la rentrée scolaire. Condition moins restrictive. On ajoute les enfants dus à cette moindre restriction, sans prendre en compte la subtilité du 15/09 (on inclut les enfants n'ayant pas atteint 18 ans au 30/09)
        enf_primaire = nb_enf(famille, decembre, ars.ars_cond.age_entree_primaire, ars.ars_cond.age_entree_college - 1)
        enf_college = nb_enf(famille, decembre, ars.ars_cond.age_entree_college, ars.ars_cond.age_entree_lycee - 1)
        enf_lycee_moins_18_ans_decembre = nb_enf(famille, decembre, ars.ars_cond.age_entree_lycee, ars.ars_cond.age_sortie_lycee - 1)
        age_en_mois_decembre_i = famille.members('age_en_mois', decembre)
        autonomie_financiere_i = famille.members('autonomie_financiere', decembre)
        enf_lycee_eligible_18_ans_decembre = famille.sum(
            ((age_en_mois_decembre_i <= 12 * ars.ars_cond.age_sortie_lycee + 2) * (age_en_mois_decembre_i >= 12 * ars.ars_cond.age_sortie_lycee) * not_(autonomie_financiere_i)),
            role = Famille.ENFANT
            )
        enf_lycee = enf_lycee_moins_18_ans_decembre + enf_lycee_eligible_18_ans_decembre

        # Plafond en fonction du nb d'enfants A CHARGE (Cf. article R543-5)
        # Le CSS énonce une majoration de 30 % par enfant, mais les arrêtés annuels publient ce
        # montant arrondi à l'euro (arrêté du 22 décembre 2023, art. 3 : 20 878 € majoré de
        # 6 263 € par enfant à charge). L'arrondi porte sur la majoration, jamais sur le plafond
        # total : 20 878 + 2 × 6 263 = 33 404 €, quand arrondir 20 878 × 1,6 donnerait 33 405 €.
        # Il se fait au plus proche, les demi-euros vers le haut : en 2022, 19 515 × 30 % =
        # 5 854,50 € est publié 5 855 €, alors que numpy.round arrondirait au pair (5 854 €).
        plafond_ars = ars.ars_plaf
        majoration_par_enfant = floor(plafond_ars.plafond_ressources * plafond_ars.majoration_par_enf_supp + 0.5)
        ars_plaf_res = plafond_ars.plafond_ressources + af_nbenf * majoration_par_enfant

        arsbase = bmaf * (
            ars.ars_m.taux_primaire * enf_primaire
            + ars.ars_m.taux_college * enf_college
            + ars.ars_m.taux_lycee * enf_lycee
            )

        # Montant de l'ARS, avec ARS différentielle si les ressources sont supérieures au plafond (voir art. R543-6-1 du CSS)
        ars_montant = max_(0, arsbase - max_(0, (base_ressources - ars_plaf_res)))

        return ars_montant * (ars_montant >= ars.montant_minimum_verse)


class crds_ars(Variable):
    calculate_output = calculate_output_add
    value_type = float
    entity = Famille
    label = "CRDS sur l'allocation de rentrée scolaire"
    reference = 'http://www.cleiss.fr/docs/regimes/regime_francea1.html'
    definition_period = YEAR

    def formula(famille, period, parameters):
        ars = famille('ars', period)

        taux_crds = parameters(period).prelevements_sociaux.contributions_sociales.crds

        montant_crds = montant_csg_crds_bareme(
            base_sans_abattement = ars,
            law_node = taux_crds,
            )

        return montant_crds


class ars_nette_crds(Variable):
    calculate_output = calculate_output_add
    value_type = float
    entity = Famille
    label = 'Allocation de rentrée scolaire nette de CRDS'
    definition_period = YEAR
    set_input = set_input_divide_by_period

    def formula(famille, period):
        ars = famille('ars', period)
        crds_af = famille('crds_ars', period)

        return ars + crds_af
