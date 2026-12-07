import logging

from numpy import busday_count, datetime64, logical_or as or_, logical_and as and_, timedelta64

from openfisca_core.periods import Period

from openfisca_france.model.base import *

log = logging.getLogger(__name__)


class assiette_allegement(Variable):
    value_type = float
    entity = Individu
    label = 'Assiette des allègements de cotisations sociales employeur'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        assiette_cotisations_sociales = individu('assiette_cotisations_sociales', period, options = [ADD])
        categorie_salarie = individu('categorie_salarie', period)
        # TODO vérifier changement d'assiette
        return assiette_cotisations_sociales * (
            (categorie_salarie == TypesCategorieSalarie.prive_non_cadre) | (categorie_salarie == TypesCategorieSalarie.prive_cadre)
            )


class coefficient_proratisation(Variable):
    value_type = float
    entity = Individu
    label = 'Coefficient de proratisation du salaire notamment pour le calcul du Smic'
    definition_period = MONTH
    set_input = set_input_dispatch_by_period

    def formula(individu, period, parameters):
        #  * Tous les calculs sont faits sur le mois *

        # Les types de contrats gérés
        contrat_de_travail = individu('contrat_de_travail', period)
        TypesContratDeTravail = contrat_de_travail.possible_values
        # [ temps_plein
        #   temps_partiel
        #   forfait_heures_semaines
        #   forfait_heures_mois
        #   forfait_heures_annee
        #   forfait_jours_annee ]

        contrat_de_travail_debut = individu('contrat_de_travail_debut', period)
        contrat_de_travail_fin = individu('contrat_de_travail_fin', period)

        # Volume des heures rémunérées à un forfait heures
        forfait_heures_remunerees_volume = individu('forfait_heures_remunerees_volume', period)  # noqa F841
        # Volume des heures rémunérées à forfait jours
        forfait_jours_remuneres_volume = individu('forfait_jours_remuneres_volume', period)
        heures_duree_collective_entreprise = individu('heures_duree_collective_entreprise', period)
        # Volume des heures rémunérées contractuellement (heures/mois, temps partiel)
        heures_remunerees_volume = individu('heures_remunerees_volume', period)
        # Volume des heures non rémunérées (convenance personnelle hors contrat/forfait)
        heures_non_remunerees_volume = individu('heures_non_remunerees_volume', period)

        # Décompte des jours en début et fin de contrat
        # http://www.gestiondelapaie.com/flux-paie/?1029-la-bonne-premiere-paye

        debut_mois = datetime64(period.start.offset('first-of', 'month'))
        fin_mois = datetime64(period.start.offset('last-of', 'month')) + timedelta64(1,
                                                                                     'D')  # busday ignores the last day

        jours_ouvres_ce_mois = busday_count(
            debut_mois,
            fin_mois,
            weekmask='1111100'
            )

        # jours travaillables sur l'intersection du contrat de travail et du mois en cours
        jours_ouvres_ce_mois_incomplet = busday_count(
            max_(contrat_de_travail_debut, debut_mois),
            min_(contrat_de_travail_fin, fin_mois),
            weekmask='1111100'
            )

        duree_legale_mensuelle = parameters(period).marche_travail.salaire_minimum.smic.nb_heures_travail_mensuel

        heures_temps_plein = where(heures_duree_collective_entreprise,
                                   heures_duree_collective_entreprise,
                                   duree_legale_mensuelle
                                   )

        jours_absence = heures_non_remunerees_volume / 7

        coefficient_proratisation_temps_partiel = heures_remunerees_volume / heures_temps_plein
        coefficient_proratisation_forfait_jours = forfait_jours_remuneres_volume / 218

        # temps plein
        coefficient = switch(
            contrat_de_travail,
            {  # temps plein
                TypesContratDeTravail.temps_plein: (
                    (jours_ouvres_ce_mois_incomplet - jours_absence)
                    / jours_ouvres_ce_mois
                    ),

                # temps partiel
                # (en l'absence du détail pour chaque jour de la semaine ou chaque semaine du mois)
                TypesContratDeTravail.temps_partiel: coefficient_proratisation_temps_partiel * (
                    (jours_ouvres_ce_mois_incomplet * coefficient_proratisation_temps_partiel - jours_absence)
                    / (jours_ouvres_ce_mois * coefficient_proratisation_temps_partiel + 1e-16)
                    ),

                TypesContratDeTravail.forfait_jours_annee: coefficient_proratisation_forfait_jours * (
                    (jours_ouvres_ce_mois_incomplet * coefficient_proratisation_forfait_jours - jours_absence)
                    / (jours_ouvres_ce_mois * coefficient_proratisation_forfait_jours + 1e-16)
                    )
                }
            )

        #      Forfait en heures
        # coefficient = (contrat_de_travail >= 2) * (contrat_de_travail <= 3) * (
        #     forfait_heures_remunerees_volume / 45.7 * 52 / 12
        #     ) +
        return (jours_ouvres_ce_mois_incomplet > 0) * coefficient


class cotisations_allegement_general(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisations sociales employeur concernées par l allègement général'
    set_input = set_input_divide_by_period
    definition_period = MONTH
    calculate_output = calculate_output_add

    def formula_2019_01_01(individu, period, parameters):
        agirc_arrco_employeur = individu('agirc_arrco_employeur', period)
        chomage_employeur = individu('chomage_employeur', period)
        contribution_equilibre_general_employeur = individu('contribution_equilibre_general_employeur', period)
        vieillesse_deplafonnee_employeur = individu('vieillesse_deplafonnee_employeur', period, options = [ADD])
        vieillesse_plafonnee_employeur = individu('vieillesse_plafonnee_employeur', period, options = [ADD])
        accident_du_travail = individu('accident_du_travail', period, options = [ADD])
        contribution_solidarite_autonomie = individu('contribution_solidarite_autonomie', period)
        famille_net_allegement = individu('famille_net_allegement', period)
        mmid_employeur_net_allegement = individu('mmid_employeur_net_allegement', period, options = [ADD])
        fnal = individu('fnal', period, options = [ADD])

        cotisations = (
            agirc_arrco_employeur
            + chomage_employeur
            + contribution_equilibre_general_employeur
            + vieillesse_deplafonnee_employeur
            + vieillesse_plafonnee_employeur
            + accident_du_travail
            + contribution_solidarite_autonomie
            + famille_net_allegement
            + mmid_employeur_net_allegement
            + fnal
            )

        return cotisations

    def formula_2026_01_01(individu, period, parameters):
        agirc_arrco_employeur = individu('agirc_arrco_employeur', period)
        chomage_employeur = individu('chomage_employeur', period)
        contribution_equilibre_general_employeur = individu('contribution_equilibre_general_employeur', period)
        vieillesse_deplafonnee_employeur = individu('vieillesse_deplafonnee_employeur', period, options = [ADD])
        vieillesse_plafonnee_employeur = individu('vieillesse_plafonnee_employeur', period, options = [ADD])
        accident_du_travail = individu('accident_du_travail', period, options = [ADD])
        contribution_solidarite_autonomie = individu('contribution_solidarite_autonomie', period)
        famille = individu('famille', period)
        mmid_employeur = individu('mmid_employeur', period, options = [ADD])
        fnal = individu('fnal', period, options = [ADD])

        cotisations = (
            agirc_arrco_employeur
            + chomage_employeur
            + contribution_equilibre_general_employeur
            + vieillesse_deplafonnee_employeur
            + vieillesse_plafonnee_employeur
            + accident_du_travail
            + contribution_solidarite_autonomie
            + famille
            + mmid_employeur
            + fnal
            )

        return cotisations


class credit_impot_competitivite_emploi(Variable):
    value_type = float
    entity = Individu
    label = "Crédit d'impôt pour la compétitivité et l'emploi (CICE)"
    end = '2018-12-31'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period
    reference = 'https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000037992483'

    def formula_2013_01_01(individu, period, parameters):
        assiette_allegement = individu('assiette_allegement', period)
        jeune_entreprise_innovante = individu('jeune_entreprise_innovante', period)  # noqa F841
        smic_proratise = individu('smic_proratise', period)
        stagiaire = individu('stagiaire', period)
        taux_cice = taux_exo_cice(assiette_allegement, smic_proratise, parameters(period).prelevements_sociaux.reductions_cotisations_sociales.cice)
        credit_impot_competitivite_emploi = taux_cice * assiette_allegement
        non_cumul = not_(stagiaire)
        association = individu('entreprise_est_association_non_lucrative', period)

        return credit_impot_competitivite_emploi * non_cumul * not_(association)


class aide_premier_salarie(Variable):
    value_type = float
    entity = Individu
    label = "Aide à l'embauche du premier salarié"
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula_2015_06_09(individu, period, parameters):
        effectif_entreprise = individu('effectif_entreprise', period)
        apprenti = individu('apprenti', period)
        contrat_de_travail_type = individu('contrat_de_travail_type', period)
        TypesContrat = contrat_de_travail_type.possible_values
        contrat_de_travail_debut = individu('contrat_de_travail_debut', period)
        contrat_de_travail_fin = individu('contrat_de_travail_fin', period)
        coefficient_proratisation = individu('coefficient_proratisation', period)
        exoneration_cotisations_employeur_jei = individu('exoneration_cotisations_employeur_jei', period)

        # Cette aide est temporaire.
        # TODO : Si toutefois elle est reconduite et modifiée pour 2017, les dates et le montant seront à
        # implémenter comme des params xml.

        eligible_contrat = and_(
            contrat_de_travail_debut >= datetime64('2015-06-09'),
            contrat_de_travail_debut <= datetime64('2016-12-31')
            )

        # Si CDD, durée du contrat doit être > 1 an
        eligible_duree = or_(
            # durée indéterminée

            contrat_de_travail_type == TypesContrat.cdi,
            # durée déterminée supérieure à 1 an
            and_(contrat_de_travail_type == TypesContrat.cdd,

                # > 6 mois
                (contrat_de_travail_fin - contrat_de_travail_debut).astype('timedelta64[M]') >= timedelta64(6, 'M')
                # Initialement, la condition était d'un contrat >= 12 mois,
                # pour les demandes transmises jusqu'au 26 janvier.
                 )
            )

        eligible_date = datetime64(period.offset(-24, 'month').start) < contrat_de_travail_debut
        eligible =\
            (effectif_entreprise == 1) * not_(apprenti) * eligible_contrat * eligible_duree * eligible_date

        # somme sur 24 mois, à raison de 500 € maximum par trimestre
        montant_max = 4000

        # non cumul avec le dispositif Jeune Entreprise Innovante (JEI)
        non_cumulee = not_(exoneration_cotisations_employeur_jei)

        # TODO comment implémenter la condition "premier employé" ? L'effectif est insuffisant en cas de rupture
        # d'un premier contrat
        # Condition : l’entreprise n’a pas conclu de contrat de travail avec un salarié,
        # au-delà de la période d’essai, dans les 12 mois précédant la nouvelle
        # embauche.

        # Si le salarié est embauché à temps partiel,
        # l’aide est proratisée en fonction de sa durée de travail.
        # TODO cette multiplication par le coefficient de proratisation suffit-elle pour le cas du temps partiel ?
        # A tester
        return eligible * (montant_max / 24) * coefficient_proratisation * non_cumulee


class aide_embauche_pme(Variable):
    value_type = float
    entity = Individu
    label = "Aide à l'embauche TPE/PME"
    reference = 'https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000031909980/'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula_2016_01_18(individu, period, parameters):
        effectif_entreprise = individu('effectif_entreprise', period)
        apprenti = individu('apprenti', period)
        contrat_de_travail_type = individu('contrat_de_travail_type', period)
        TypesContrat = contrat_de_travail_type.possible_values
        contrat_de_travail_debut = individu('contrat_de_travail_debut', period)
        contrat_de_travail_fin = individu('contrat_de_travail_fin', period)
        coefficient_proratisation = individu('coefficient_proratisation', period)
        smic_proratise = individu('smic_proratise', period)
        salaire_de_base = individu('salaire_de_base', period)
        exoneration_cotisations_employeur_jei = individu('exoneration_cotisations_employeur_jei', period)
        aide_premier_salarie = individu('aide_premier_salarie', period)

        # Cette aide est temporaire.
        # Si toutefois elle est reconduite et modifiée, les dates et le montant seront à implémenter comme
        # des params xml.

        # jusqu’à 1,3 fois le Smic
        eligible_salaire = salaire_de_base <= (1.3 * smic_proratise)

        # pour les PME
        eligible_effectif = effectif_entreprise < 250

        non_cumulee = and_(
            # non cumulable avec l'aide pour la première embauche
            # qui est identique, si ce n'est qu'elle couvre tous les salaires
            aide_premier_salarie == 0,
            # non cumul avec le dispositif Jeune Entreprise Innovante (JEI)
            not_(exoneration_cotisations_employeur_jei)
            )

        eligible_contrat = and_(
            contrat_de_travail_debut >= datetime64('2016-01-18'),
            contrat_de_travail_debut <= datetime64('2017-06-30')
            )

        # Si CDD, durée du contrat doit être > 1 an
        eligible_duree = or_(
            # durée indéterminée
            contrat_de_travail_type == TypesContrat.cdi,
            # durée déterminée supérieure à 1 an
            and_(
                # CDD
                contrat_de_travail_type == TypesContrat.cdd,
                # > 6 mois
                (contrat_de_travail_fin - contrat_de_travail_debut).astype('timedelta64[M]') >= timedelta64(6, 'M')
                )
            )

        # Valable 2 ans seulement
        eligible_date = datetime64(period.offset(-24, 'month').start) < contrat_de_travail_debut

        eligible = (
            eligible_salaire
            * eligible_effectif
            * non_cumulee
            * eligible_contrat
            * eligible_duree
            * eligible_date
            * not_(apprenti)
            )

        # somme sur 24 mois, à raison de 500 € maximum par trimestre
        montant_max = 4000

        # Si le salarié est embauché à temps partiel,
        # l’aide est proratisée en fonction de sa durée de travail.
        # TODO cette multiplication par le coefficient de proratisation suffit-elle pour le cas du temps partiel ?
        # A tester

        return eligible * (montant_max / 24) * coefficient_proratisation


class smic_proratise(Variable):
    value_type = float
    entity = Individu
    label = 'Smic proratisé (mensuel)'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        coefficient_proratisation = individu('coefficient_proratisation', period)
        parameters = parameters(period)
        smic_horaire_brut = parameters.marche_travail.salaire_minimum.smic.smic_b_horaire
        nbh_travail = parameters.marche_travail.salaire_minimum.smic.nb_heures_travail_mensuel

        smic_proratise = coefficient_proratisation * smic_horaire_brut * nbh_travail

        return smic_proratise


class allegement_general(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale des cotisations patronales (dite réduction Fillon)'
    reference = 'https://www.service-public.fr/professionnels-entreprises/vosdroits/F24542'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    # Attention : cet allègement a des règles de cumul spécifiques

    def formula_2005_07_01(individu, period, parameters):
        stagiaire = individu('stagiaire', period)
        apprenti = individu('apprenti', period)
        allegement_mode_recouvrement = individu('allegement_general_mode_recouvrement', period)
        exoneration_cotisations_employeur_jei = individu('exoneration_cotisations_employeur_jei', period)
        exoneration_cotisations_employeur_tode = individu('exoneration_cotisations_employeur_tode', period)
        non_cumulee = not_(exoneration_cotisations_employeur_jei + exoneration_cotisations_employeur_tode)

        # switch on 3 possible payment options
        allegement = switch_on_allegement_mode(
            individu, period, parameters,
            allegement_mode_recouvrement,
            'allegement_general',
            )

        return allegement * not_(stagiaire) * not_(apprenti) * non_cumulee


def compute_allegement_general(individu, period, parameters):
    '''
        Exonération générale de cotisations patronales
        https://www.service-public.fr/professionnels-entreprises/vosdroits/F24542
    '''

    assiette = individu('assiette_allegement', period)
    taux_allegement_general = individu('taux_allegement_general', period)

    # Montant de l'allegment
    return taux_allegement_general * assiette


class taux_allegement_general(Variable):
    value_type = float
    entity = Individu
    label = 'Taux de réduction générale des cotisations employeur'
    definition_period = MONTH
    is_period_size_independent = True
    set_input = set_input_dispatch_by_period

    def formula_2026_01_01(individu, period, parameters):
        assiette = individu('assiette_allegement', period)
        coefficient_proratisation = individu('coefficient_proratisation', period)
        params = parameters(period)
        params_reduction_generale = params.prelevements_sociaux.reductions_cotisations_sociales.allegement_general
        smic_reference = params_reduction_generale.ensemble_des_entreprises.smic_reference
        nombre_heures_smic_mensuel = params.marche_travail.salaire_minimum.smic.nb_heures_travail_mensuel
        smic_proratise = (
            coefficient_proratisation
            * smic_reference
            * nombre_heures_smic_mensuel
            )
        effectif_entreprise = individu('effectif_entreprise', period)

        seuil_taille_entreprise = params_reduction_generale.ensemble_des_entreprises.seuil_taille_entreprise
        t_delta = where(effectif_entreprise < seuil_taille_entreprise, params_reduction_generale.ensemble_des_entreprises.t_delta_petites_entreprises, params_reduction_generale.ensemble_des_entreprises.t_delta_grandes_entreprises)
        t_min = params_reduction_generale.ensemble_des_entreprises.t_min
        seuil_sortie = params_reduction_generale.ensemble_des_entreprises.plafond
        puissance = params_reduction_generale.ensemble_des_entreprises.puissance
        remuneration = (assiette + 1e-16)
        ratio_salaire_smic = remuneration / smic_proratise
        condition_sortie_seuil = ratio_salaire_smic < seuil_sortie

        taux_allegement_general = t_min + round_(
            t_delta * (max_(((1 / 2) * (3 * (smic_proratise / remuneration) - 1)), 0) ** puissance), 4)

        taux_allegement_general = condition_sortie_seuil * taux_allegement_general
        taux_allegement_general = min_(t_min + t_delta, taux_allegement_general)

        return taux_allegement_general

    def formula(individu, period, parameters):
        # Calcul du taux
        # Le montant maximum de l’allègement dépend de l’effectif de l’entreprise.
        # Le montant est calculé chaque année civile, pour chaque salarié ;
        # il est égal au produit de la totalité de la rémunération annuelle telle
        # que visée à l’article L. 242-1 du code de la Sécurité sociale par un
        # coefficient.
        # Ce montant est majoré de 10 % pour les entreprises de travail temporaire
        # au titre des salariés temporaires pour lesquels elle est tenue à
        # l’obligation d’indemnisation compensatrice de congés payés.

        assiette = individu('assiette_allegement', period)
        smic_proratise = individu('smic_proratise', period)
        effectif_entreprise = individu('effectif_entreprise', period)

        allegement_general = parameters(period).prelevements_sociaux.reductions_cotisations_sociales.allegement_general

        # Du 2003-07-01 au 2005-06-30
        if date(2003, 7, 1) <= period.start.date <= date(2005, 6, 30):
            seuil = allegement_general.entreprises_ayant_signe_un_accord_de_rtt_avant_le_30_06_2003.plafond
            tx_max = allegement_general.entreprises_ayant_signe_un_accord_de_rtt_avant_le_30_06_2003.reduction_maximale
        # Du 2005-07-01 au 2019-12-31
        elif date(2005, 7, 1) <= period.start.date <= date(2019, 12, 31):
            seuil = allegement_general.ensemble_des_entreprises.plafond
            petite_entreprise = (effectif_entreprise < 20)
            tx_max = (
                allegement_general.ensemble_des_entreprises.entreprises_de_20_salaries_et_plus
                * not_(petite_entreprise)
                + allegement_general.ensemble_des_entreprises.entreprises_de_moins_de_20_salaries
                * petite_entreprise
                )
        # Après le 2019-12-31
        elif date(2019, 12, 31) <= period.start.date <= date(2025, 12, 31):
            seuil = allegement_general.ensemble_des_entreprises.plafond
            petite_entreprise = (effectif_entreprise < 50)
            tx_max = (
                allegement_general.ensemble_des_entreprises.entreprises_de_50_salaries_et_plus
                * not_(petite_entreprise)
                + allegement_general.ensemble_des_entreprises.entreprises_de_moins_de_50_salaries
                * petite_entreprise
                )

        if seuil <= 1:
            return 0
        ratio_smic_salaire = smic_proratise / (assiette + 1e-16)
        # règle d'arrondi: 4 décimales au dix-millième le plus proche
        taux_allegement_general = round_(tx_max * min_(1, max_(seuil * ratio_smic_salaire - 1, 0) / (seuil - 1)), 4)

        return taux_allegement_general


class allegement_cotisation_allocations_familiales(Variable):
    value_type = float
    label = "Allègement des cotisations d'allocations familiales sur les bas et moyens salaires"
    entity = Individu
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-dallocations-famil/la-reduction-du-taux-de-la-cotis.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period
    end = '2025-12-31'

    def formula_2015_01_01(individu, period, parameters):
        allegement_cotisation_allocations_familiales_base = individu('allegement_cotisation_allocations_familiales_base', period)
        # Si l'employeur fait le choix de la TO-DE alors celle-ci remplace l'allègement de cotisation des allocations familiales.
        choix_exoneration_cotisations_employeur_agricole = individu('choix_exoneration_cotisations_employeur_agricole', period)
        return allegement_cotisation_allocations_familiales_base * not_(choix_exoneration_cotisations_employeur_agricole)


class allegement_cotisation_allocations_familiales_base(Variable):
    value_type = float
    label = "Allègement des cotisations d'allocations familiales sur les bas et moyens salaires"
    entity = Individu
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-dallocations-famil/la-reduction-du-taux-de-la-cotis.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period
    end = '2025-12-31'

    def formula_2015_01_01(individu, period, parameters):
        stagiaire = individu('stagiaire', period)
        apprenti = individu('apprenti', period)
        allegement_mode_recouvrement =\
            individu('allegement_cotisation_allocations_familiales_mode_recouvrement', period)
        exoneration_cotisations_employeur_jei = individu('exoneration_cotisations_employeur_jei', period)

        non_cumulee = not_(exoneration_cotisations_employeur_jei)

        # propose 3 modes de paiement possibles
        allegement = switch_on_allegement_mode(
            individu, period, parameters,
            allegement_mode_recouvrement,
            'allegement_cotisation_allocations_familiales_base',
            )

        return allegement * not_(stagiaire) * not_(apprenti) * non_cumulee


def compute_allegement_cotisation_allocations_familiales_base(individu, period, parameters):
    '''
        La réduction du taux de la cotisation d’allocations familiales
    '''
    assiette = individu('assiette_allegement', period)
    smic_proratise = individu('smic_proratise', period)
    law = parameters(period).prelevements_sociaux.reductions_cotisations_sociales.allegement_cotisation_allocations_familiales
    taux_reduction = law.reduction
    coefficient_proratisation = individu('coefficient_proratisation', period)
    if period.start.date < date(2024, 1, 1):
        plafond_reduction = law.plafond_smic * smic_proratise
    elif date(2024, 1, 1) <= period.start.date < date(2025, 1, 1):
        parameters_smic_2023_12 = parameters('2023-12').marche_travail.salaire_minimum.smic
        smic_horaire_brut_2023_12 = parameters_smic_2023_12.smic_b_horaire
        nbh_travail_2023_12 = parameters_smic_2023_12.nb_heures_travail_mensuel

        smic_proratise_2O23_12 = coefficient_proratisation * smic_horaire_brut_2023_12 * nbh_travail_2023_12
        plafond_reduction = max_(law.plafond_smic_courant * smic_proratise, law.plafond_smic_2023_12_31 * smic_proratise_2O23_12)
    else:
        smic_horaire_brut_2025_1 = parameters('2025-01-01').marche_travail.salaire_minimum.smic.smic_b_horaire
        nbh_travail_2025_1 = parameters('2025-01-01').marche_travail.salaire_minimum.smic.nb_heures_travail_mensuel
        smic_proratise_2025_1 = coefficient_proratisation * smic_horaire_brut_2025_1 * nbh_travail_2025_1
        plafond_reduction = law.plafond_smic_2025_01_01 * smic_proratise_2025_1

    # Montant de l'allegment
    return (assiette < plafond_reduction) * taux_reduction * assiette


class allegement_cotisation_maladie(Variable):
    value_type = float
    entity = Individu
    definition_period = MONTH
    set_input = set_input_divide_by_period
    label = 'Allègement des cotisations employeur d’assurance maladie sur les bas et moyens salaires (Ex-CICE)'
    reference = 'https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000037947559'
    end = '2025-12-31'

    def formula_2019_01_01(individu, period, parameters):
        allegement_cotisation_maladie_base = individu('allegement_cotisation_maladie_base', period)
        # Si l'employeur fait le choix de la TO-DE alors celle-ci remplace l'allègement de cotisation maladie.
        choix_exoneration_cotisations_employeur_agricole = individu('choix_exoneration_cotisations_employeur_agricole', period)
        return allegement_cotisation_maladie_base * not_(choix_exoneration_cotisations_employeur_agricole)


class allegement_cotisation_maladie_base(Variable):
    value_type = float
    entity = Individu
    definition_period = MONTH
    set_input = set_input_divide_by_period
    label = 'Allègement des cotisations employeur d’assurance maladie sur les bas et moyens salaires (Ex-CICE)'
    reference = 'https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000037947559'
    end = '2025-12-31'

    def formula_2019_01_01(individu, period, parameters):
        # propose 3 modes de paiement possibles
        allegement_mode_recouvrement = individu('allegement_cotisation_maladie_mode_recouvrement', period)

        allegement = switch_on_allegement_mode(
            individu, period, parameters,
            allegement_mode_recouvrement,
            'allegement_cotisation_maladie_base',
            )

        return allegement


def compute_allegement_cotisation_maladie_base(individu, period, parameters):
    '''
        Le calcul de l'allègement de cotisation maladie sur les bas et moyens salaires (Ex-CICE).
    '''
    allegement_mmid = parameters(period).prelevements_sociaux.reductions_cotisations_sociales.alleg_gen.mmid

    assiette_allegement = individu('assiette_allegement', period)
    smic_proratise = individu('smic_proratise', period)
    coefficient_proratisation = individu('coefficient_proratisation', period)
    if period.start.date < date(2024, 1, 1):
        plafond_allegement_mmid = allegement_mmid.plafond * smic_proratise
    elif date(2024, 1, 1) <= period.start.date < date(2025, 1, 1):
        parameters_smic_2023_12 = parameters('2023-12').marche_travail.salaire_minimum.smic
        smic_horaire_brut_2023_12 = parameters_smic_2023_12.smic_b_horaire
        nbh_travail_2023_12 = parameters_smic_2023_12.nb_heures_travail_mensuel
        smic_proratise_2O23_12 = coefficient_proratisation * smic_horaire_brut_2023_12 * nbh_travail_2023_12
        plafond_allegement_mmid = max_(allegement_mmid.plafond_smic_courant * smic_proratise, allegement_mmid.plafond_smic_2023_12_31 * smic_proratise_2O23_12)
    else:
        smic_horaire_brut_2025_1 = parameters('2025-01-01').marche_travail.salaire_minimum.smic.smic_b_horaire
        nbh_travail_2025_1 = parameters('2025-01-01').marche_travail.salaire_minimum.smic.nb_heures_travail_mensuel
        smic_proratise_2025_1 = coefficient_proratisation * smic_horaire_brut_2025_1 * nbh_travail_2025_1
        plafond_allegement_mmid = allegement_mmid.plafond_smic_2025_01_01 * smic_proratise_2025_1

    sous_plafond = assiette_allegement <= plafond_allegement_mmid
    return sous_plafond * allegement_mmid.taux * assiette_allegement


###############################
#  Helper functions and classes
###############################


def switch_on_allegement_mode(individu, period, parameters, mode_recouvrement, variable_name):
    '''
        Switch on 3 possible payment options for allegements

        Name of the computation method specific to the allegement
        should precisely be the variable name prefixed with 'compute_'
    '''
    compute_function = globals()['compute_' + variable_name]
    TypesAllegementModeRecouvrement = mode_recouvrement.possible_values
    recouvrement_fin_annee = (mode_recouvrement == TypesAllegementModeRecouvrement.fin_d_annee)
    recouvrement_anticipe = (mode_recouvrement == TypesAllegementModeRecouvrement.anticipe)
    recouvrement_progressif = (mode_recouvrement == TypesAllegementModeRecouvrement.progressif)

    return (
        (recouvrement_fin_annee * compute_allegement_annuel(individu, period, parameters, variable_name, compute_function))
        + (recouvrement_anticipe * compute_allegement_anticipe(individu, period, parameters, variable_name, compute_function))
        + (recouvrement_progressif * compute_allegement_progressif(individu, period, parameters, variable_name, compute_function))
        )


def compute_allegement_annuel(individu, period, parameters, variable_name, compute_function):
    if period.start.month < 12:
        return 0
    if period.start.month == 12:
        return sum(
            compute_function(individu, sub_period, parameters)
            for sub_period in period.this_year.get_subperiods(MONTH)
            )


def compute_allegement_anticipe(individu, period, parameters, variable_name, compute_function):
    if period.start.month < 12:
        return compute_function(individu, period.first_month, parameters)
    if period.start.month == 12:
        cumul = individu(
            variable_name,
            Period(('month', period.start.offset('first-of', 'year'), 11)), options = [ADD])
        return sum(
            compute_function(individu, sub_period, parameters)
            for sub_period in period.this_year.get_subperiods(MONTH)
            ) - cumul


def compute_allegement_progressif(individu, period, parameters, variable_name, compute_function):
    if period.start.month == 1:
        return compute_function(individu, period.first_month, parameters)

    if period.start.month > 1:
        up_to_this_month = Period(('month', period.start.offset('first-of', 'year'), period.start.month))
        up_to_previous_month = Period(('month', period.start.offset('first-of', 'year'), period.start.month - 1))
        cumul = individu(variable_name, up_to_previous_month, options = [ADD])
        return sum(
            compute_function(individu, sub_period, parameters)
            for sub_period in up_to_this_month.get_subperiods(MONTH)
            ) - cumul


def taux_exo_cice(assiette_allegement, smic_proratise, cice):
    taux_cice = ((assiette_allegement / (smic_proratise + 1e-16)) <= cice.plafond_smic) * cice.taux
    return taux_cice


def _allegement_general_taux_repartition(individu, period, parameters):
    '''Taux couverts servant a ventiler la reduction generale.'''
    parameter_period = (
        period
        if period.start.year <= 2026
        else period.this_year.start.offset(-1, 'day')
        )
    params = parameters(parameter_period)
    effectif_entreprise = individu('effectif_entreprise', period)
    params_allegement = (
        params.prelevements_sociaux.reductions_cotisations_sociales.allegement_general.ensemble_des_entreprises
        )

    if period.start.year >= 2026:
        seuil_effectif = params_allegement.seuil_taille_entreprise
        taux_delta = where(
            effectif_entreprise < seuil_effectif,
            params_allegement.t_delta_petites_entreprises,
            params_allegement.t_delta_grandes_entreprises,
            )
        taux_maximal = params_allegement.t_min + taux_delta
        ajustement_mmid = 0
        ajustement_famille = 0
    else:
        seuil_effectif = 50
        taux_maximal = where(
            effectif_entreprise < seuil_effectif,
            params_allegement.entreprises_de_moins_de_50_salaries,
            params_allegement.entreprises_de_50_salaries_et_plus,
            )
        # Avant la RGDU, les bandeaux maladie et famille etaient des dispositifs
        # distincts : seule la cotisation au taux reduit entrait dans Fillon.
        ajustement_mmid = -0.06
        ajustement_famille = -0.018

    taux_fnal = where(effectif_entreprise < seuil_effectif, 0.001, 0.005)
    taux = {
        'mmid': params.prelevements_sociaux.cotisations_securite_sociale_regime_general.mmid.employeur.maladie.rates[
            0
            ]
        + ajustement_mmid,
        'vieillesse': (
            params.prelevements_sociaux.cotisations_securite_sociale_regime_general.cnav.employeur.vieillesse_plafonnee.rates[
                0
                ]
            + params.prelevements_sociaux.cotisations_securite_sociale_regime_general.cnav.employeur.vieillesse_deplafonnee.rates[
                0
                ]
            ),
        'csa': params.prelevements_sociaux.cotisations_securite_sociale_regime_general.csa.employeur.csa.rates[
            0
            ],
        'famille': params.prelevements_sociaux.cotisations_securite_sociale_regime_general.famille.employeur.famille.rates[
            0
            ]
        + ajustement_famille,
        'agirc_arrco': params.prelevements_sociaux.regimes_complementaires_retraite_secteur_prive.agirc_arrco.employeur.agirc_arrco.rates[
            0
            ],
        'ceg': params.prelevements_sociaux.regimes_complementaires_retraite_secteur_prive.ceg.employeur.ceg.rates[
            0
            ],
        'chomage': params.prelevements_sociaux.cotisations_regime_assurance_chomage.chomage.employeur.chomage.rates[
            0
            ],
        'fnal': taux_fnal,
        }
    # L'AT-MP mutualise est le residuel du coefficient maximal. Cela evite de
    # dupliquer dans cette extension un taux deja defini par la RGDU.
    taux['accident_du_travail'] = taux_maximal - sum(taux.values())
    return taux, taux_maximal


def _allegement_general_part(individu, period, parameters, part):
    allegement_general = individu('allegement_general', period)
    taux, taux_maximal = _allegement_general_taux_repartition(
        individu, period, parameters
        )
    return round_(allegement_general * taux[part] / taux_maximal, decimals=2)


class allegement_general_mmid_employeur(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part MMID'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'mmid')


class mmid_employeur_net_allegement_general(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation maladie versée après allègement'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        mmid_employeur = individu('mmid_employeur', period)
        allegement_general_mmid_employeur = individu(
            'allegement_general_mmid_employeur', period
            )
        return min_(0, mmid_employeur + allegement_general_mmid_employeur)


class allegement_general_vieillesse_employeur(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part vieillesse employeur'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'vieillesse')


class vieillesse_employeur_net_allegement(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation vieillesse versée après allègement'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        vieillesse_employeur = individu('vieillesse_employeur', period)
        allegement_general_vieillesse_employeur = individu(
            'allegement_general_vieillesse_employeur', period
            )
        return min_(0, vieillesse_employeur + allegement_general_vieillesse_employeur)


class allegement_general_csa(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part contribution solidarité autonomie'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'csa')


class contribution_solidarite_autonomie_net_allegement(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation CSA versée après allègement'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        contribution_solidarite_autonomie = individu(
            'contribution_solidarite_autonomie', period
            )
        allegement_general_csa = individu('allegement_general_csa', period)
        return min_(0, contribution_solidarite_autonomie + allegement_general_csa)


class allegement_general_famille(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part famille'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'famille')


class famille_net_allegement_general(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation famille versée après allègement général'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        famille = individu('famille', period)
        allegement_general_famille = individu('allegement_general_famille', period)
        return min_(0, famille + allegement_general_famille)


class allegement_general_agirc_arrco(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part Agirc-Arrco'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'agirc_arrco')


class agirc_arrco_employeur_net_allegement(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation Agirc arrco versée après allègement'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        agirc_arrco_employeur = individu('agirc_arrco_employeur', period)
        allegement_general_agirc_arrco = individu(
            'allegement_general_agirc_arrco', period
            )
        return min_(0, agirc_arrco_employeur + allegement_general_agirc_arrco)


class allegement_general_ceg(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part CEG'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'ceg')


class contribution_equilibre_general_employeur_net_allegement(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation CEG versée après allègement'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        contribution_equilibre_general_employeur = individu(
            'contribution_equilibre_general_employeur', period
            )
        allegement_general_ceg = individu('allegement_general_ceg', period)
        return min_(
            0, contribution_equilibre_general_employeur + allegement_general_ceg
            )


class allegement_general_chomage(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part chômage'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'chomage')


class cotisations_employeur_assurance_chomage_net_allegement(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation chomage versée après allègement'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        cotisations_employeur_assurance_chomage = individu(
            'cotisations_employeur_assurance_chomage', period
            )
        allegement_general_chomage = individu('allegement_general_chomage', period)
        return min_(
            0, cotisations_employeur_assurance_chomage + allegement_general_chomage
            )


class allegement_general_fnal(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part Fnal'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(individu, period, parameters, 'fnal')


class allegement_general_accident_du_travail(Variable):
    value_type = float
    entity = Individu
    label = 'Réduction générale part AT-MP'
    definition_period = MONTH
    calculate_output = calculate_output_add
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        return _allegement_general_part(
            individu, period, parameters, 'accident_du_travail'
            )


class fnal_net_allegement(Variable):
    value_type = float
    entity = Individu
    label = 'Cotisation Fnal versée après allègement'
    reference = 'https://www.urssaf.fr/portail/home/employeur/calculer-les-cotisations/les-taux-de-cotisations/la-cotisation-maladie---maternit.html'
    definition_period = MONTH
    set_input = set_input_divide_by_period

    def formula(individu, period, parameters):
        fnal = individu('fnal', period)
        allegement_general_fnal = individu('allegement_general_fnal', period)
        return min_(0, fnal + allegement_general_fnal)
