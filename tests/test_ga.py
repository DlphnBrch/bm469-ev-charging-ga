import random
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from config import ExperimentConfig
from src.data_loader import ChargingSession
from src.ga import (
    _next_generation,
    apply_elitism,
    initialize_population,
    run_genetic_algorithm,
    single_point_crossover,
    time_shift_mutation,
    tournament_selection,
)
from src.simulation import evaluate_chromosome


class Draws:
    """Bir operatörü tam olarak istenen rastgele sayılarla sınar."""

    def __init__(self, *numbers):
        self.numbers = iter(numbers)

    def random(self):
        return next(self.numbers)


def vehicle(index, first=0, last=5):
    origin = datetime(2019, 5, 1, tzinfo=timezone.utc)
    return ChargingSession(
        session_id=f"S{index}",
        connection_time=origin + timedelta(minutes=30 * first),
        disconnect_time=origin + timedelta(minutes=30 * (last + 1)),
        kwh_target=3.5,
        arrival_slot=first,
        departure_slot=last + 1,
        required_slots=1,
        last_slot_fraction=1.0,
        is_physically_feasible=True,
    )


class OperatorTests(unittest.TestCase):
    def test_initial_population_covers_both_time_bounds(self):
        sessions = [vehicle(1, 2, 4), vehicle(2, 1, 1)]
        cfg = ExperimentConfig(population_size=2)
        population = initialize_population(sessions, cfg, Draws(0, 0, 0.9999, 0.1))
        self.assertEqual(population, [[2, 1], [4, 1]])

    def test_tournament_compares_distinct_participants_only(self):
        population = [[0], [1], [2], [3]]
        # Aynı çekiliş değeri iki kez gelse de ilk iki farklı aday yarışır.
        winner = tournament_selection(population, [9, 4, 1, 7], 2, Draws(0, 0))
        self.assertEqual(winner, [1])
        winner[0] = 99
        self.assertEqual(population[1], [1])
        with self.assertRaises(ValueError):
            tournament_selection(population, [9, 4, 1, 7], 5, Draws())

    def test_tournament_and_elitism_prioritize_valid_plans(self):
        population = [[0], [1], [2], [3]]
        costs = [1, 3, 2, 2]
        valid = [False, True, True, True]
        winner = tournament_selection(population, costs, 4, Draws(0, 0, 0, 0), valid)
        self.assertEqual(winner, [2])
        ev = evaluate_chromosome([0], [vehicle(1)], ExperimentConfig())
        evaluations = [replace(ev, fitness=f, is_valid=v) for f, v in zip(costs, valid)]
        elites = apply_elitism(population, evaluations, 3)
        self.assertEqual(elites, [[2], [3], [1]])
        elites[0][0] = 99
        self.assertEqual(population[2], [2])
        self.assertEqual(apply_elitism(population, evaluations, 0), [])

    def test_crossover_middle_cut_and_no_aliases(self):
        a, b = [1, 2, 3, 4], [5, 6, 7, 8]
        children = single_point_crossover(a, b, 1, Draws(0.99, 0.5))
        self.assertEqual(children, ([1, 2, 7, 8], [5, 6, 3, 4]))
        children[0][0] = 99
        self.assertEqual(a, [1, 2, 3, 4])
        self.assertEqual(b, [5, 6, 7, 8])

    def test_zero_rate_and_one_gene_copy_the_parents(self):
        a, b = [0, 1], [2, 3]
        children = single_point_crossover(a, b, 0, Draws(0))
        self.assertEqual(children, (a, b))
        self.assertIsNot(children[0], a)
        self.assertIsNot(children[1], b)
        self.assertEqual(single_point_crossover([1], [2], 1, Draws()), ([1], [2]))
        with self.assertRaises(ValueError):
            single_point_crossover([1], [2, 3], 1, Draws())

    def test_mutation_at_both_boundaries_and_fixed_time(self):
        sessions = [vehicle(1), vehicle(2), vehicle(3, 3, 3)]
        cfg = ExperimentConfig(mutation_rate=1, mutation_max_shift=2)
        original = [0, 5, 3]
        mutated = time_shift_mutation(original, sessions, cfg, Draws(0, 0.99, 0, 0, 0))
        self.assertEqual(mutated, [2, 3, 3])
        self.assertEqual(original, [0, 5, 3])
        for other in (replace(cfg, mutation_rate=0), replace(cfg, mutation_max_shift=0)):
            same = time_shift_mutation(original, sessions, other, Draws(0, 0, 0))
            self.assertEqual(same, original)
            self.assertIsNot(same, original)

    def test_mutation_can_move_in_both_directions_but_never_by_zero(self):
        cfg = ExperimentConfig(mutation_rate=1, mutation_max_shift=2)
        for draw, expected in ((0, 0), (0.25, 1), (0.5, 3), (0.75, 4)):
            child = time_shift_mutation([2], [vehicle(1)], cfg, Draws(0, draw))
            self.assertEqual(child, [expected])


class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.cfg = ExperimentConfig(population_size=7, generations=5, elitism_count=2)
        self.sessions = [vehicle(i) for i in range(6)]

    def test_odd_number_of_children_and_elites(self):
        rng = random.Random(42)
        original = initialize_population(self.sessions, self.cfg, rng)
        evaluations = [evaluate_chromosome(c, self.sessions, self.cfg) for c in original]
        children = _next_generation(original, evaluations, self.sessions, self.cfg, rng)
        self.assertEqual(len(children), self.cfg.population_size)
        self.assertEqual(children[:2], apply_elitism(original, evaluations, 2))
        self.assertEqual(len({id(c) for c in children}), 7)

    def test_history_includes_initial_population_and_is_reproducible(self):
        run = run_genetic_algorithm(self.sessions, self.cfg, 42, 16.5)
        again = run_genetic_algorithm(self.sessions, self.cfg, 42, 16.5)
        initial = run_genetic_algorithm(self.sessions, replace(self.cfg, generations=0), 42, 16.5)
        self.assertEqual(len(run.fitness_history), self.cfg.generations + 1)
        self.assertEqual(initial.best_generation, 0)
        self.assertEqual(run.fitness_history[0], initial.best_eval.fitness)
        self.assertEqual(run.fitness_history, again.fitness_history)
        self.assertEqual(run.cost_history, again.cost_history)
        self.assertEqual(run.best_chromosome, again.best_chromosome)
        self.assertEqual(run.fitness_history[run.best_generation], run.best_eval.fitness)
        self.assertEqual(run.best_eval, evaluate_chromosome(run.best_chromosome, self.sessions, self.cfg, 16.5))
        for i in range(1, len(run.fitness_history)):
            if run.valid_history[i] == run.valid_history[i - 1]:
                self.assertLessEqual(run.fitness_history[i], run.fitness_history[i - 1])
            else:
                self.assertTrue(run.valid_history[i])

    def test_impossible_problem_stays_invalid_even_with_zero_penalties(self):
        fixed = [vehicle(i, 0, 0) for i in range(6)]
        cfg = replace(self.cfg, penalty_grid_excess=0)
        run = run_genetic_algorithm(fixed, cfg, 13)
        self.assertFalse(run.best_eval.is_valid)
        self.assertEqual(run.best_eval.peak_power_kw, 42)
        self.assertEqual(run.best_generation, 0)

    def test_invalid_parameters_fail_before_evolution(self):
        for changes in ({"population_size": 0}, {"generations": -1}, {"tournament_size": 8},
                        {"tournament_size": 0}, {"elitism_count": 8}, {"mutation_max_shift": -1},
                        {"mutation_rate": -0.1}, {"crossover_rate": 1.1}, {"generations": 2.5}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                run_genetic_algorithm(self.sessions, replace(self.cfg, **changes), 42)
