import random
import time
from dataclasses import dataclass
from typing import List, Tuple
from config import ExperimentConfig
from src.data_loader import ChargingSession
from src.simulation import (
    EvaluationResult,
    evaluate_chromosome,
    get_valid_start_bounds,
    repair_chromosome,
)


@dataclass
class GARunResult:
    seed: int
    best_chromosome: List[int]
    best_eval: EvaluationResult
    fitness_history: List[float]
    cost_history: List[float]
    elapsed_seconds: float


def initialize_population(
    sessions: List[ChargingSession],
    cfg: ExperimentConfig,
    rng: random.Random,
) -> List[List[int]]:
    """Başlangıç popülasyonunu oturumların geçerli [earliest, latest] aralıklarından üretir."""
    population: List[List[int]] = []
    for _ in range(cfg.population_size):
        chrom = []
        for s in sessions:
            earliest, latest = get_valid_start_bounds(s)
            chrom.append(rng.randint(earliest, latest))
        chrom = repair_chromosome(chrom, sessions, cfg)
        population.append(chrom)
    return population


def tournament_selection(
    population: List[List[int]],
    fitnesses: List[float],
    tournament_size: int,
    rng: random.Random,
) -> List[int]:
    """Turnuva Seçimi: Rastgele k birey seçer ve uygunluk değeri en düşük (en iyi) olanı döndürür."""
    indices = rng.sample(range(len(population)), tournament_size)
    best_idx = min(indices, key=lambda idx: fitnesses[idx])
    return list(population[best_idx])


def single_point_crossover(
    parent1: List[int],
    parent2: List[int],
    crossover_rate: float,
    rng: random.Random,
) -> Tuple[List[int], List[int]]:
    """Tek Noktalı Çaprazlama: Tek bir kesme noktasından iki ebeveynin genlerini birleştirir."""
    n = len(parent1)
    if n < 2 or rng.random() > crossover_rate:
        return list(parent1), list(parent2)

    cut_point = rng.randint(1, n - 1)
    child1 = parent1[:cut_point] + parent2[cut_point:]
    child2 = parent2[:cut_point] + parent1[cut_point:]
    return child1, child2


def time_shift_mutation(
    chromosome: List[int],
    sessions: List[ChargingSession],
    cfg: ExperimentConfig,
    rng: random.Random,
) -> List[int]:
    """
    Zaman Kaydırma Mutasyonu:
    Seçilen genlerin şarj başlangıç zamanını [-max_shift, +max_shift] aralığında
    rastgele bir slot miktarı kadar öne veya arkaya kaydırır.
    """
    mutated = list(chromosome)
    for i, s in enumerate(sessions):
        if rng.random() < cfg.mutation_rate:
            shift = rng.choice([d for d in range(-cfg.mutation_max_shift, cfg.mutation_max_shift + 1) if d != 0])
            earliest, latest = get_valid_start_bounds(s)
            new_slot = max(earliest, min(mutated[i] + shift, latest))
            mutated[i] = new_slot
    return mutated


def apply_elitism(
    population: List[List[int]],
    evaluations: List[EvaluationResult],
    elitism_count: int,
) -> List[List[int]]:
    """Elitizm: En iyi elitism_count bireyi bozmadan bir sonraki nesle aktarır."""
    paired = sorted(zip(population, evaluations), key=lambda item: item[1].fitness)
    return [list(chrom) for chrom, _ in paired[:elitism_count]]


def run_genetic_algorithm(
    sessions: List[ChargingSession],
    cfg: ExperimentConfig,
    seed: int,
    origin_hour: float = 0.0,
) -> GARunResult:
    """Tek bir seed için uçtan uca Genetik Algoritma döngüsünü çalıştırır."""
    start_time = time.perf_counter()
    rng = random.Random(seed)

    population = initialize_population(sessions, cfg, rng)
    evaluations = [evaluate_chromosome(ind, sessions, cfg, origin_hour) for ind in population]

    fitness_history: List[float] = []
    cost_history: List[float] = []

    best_idx = min(range(len(population)), key=lambda i: evaluations[i].fitness)
    global_best_chrom = list(population[best_idx])
    global_best_eval = evaluations[best_idx]

    for _gen in range(cfg.generations):
        fitnesses = [ev.fitness for ev in evaluations]

        # 1. Elitizm
        next_population = apply_elitism(population, evaluations, cfg.elitism_count)

        # 2. Seçim, Çaprazlama, Mutasyon ve Onarım
        while len(next_population) < cfg.population_size:
            p1 = tournament_selection(population, fitnesses, cfg.tournament_size, rng)
            p2 = tournament_selection(population, fitnesses, cfg.tournament_size, rng)

            c1, c2 = single_point_crossover(p1, p2, cfg.crossover_rate, rng)

            c1 = time_shift_mutation(c1, sessions, cfg, rng)
            c2 = time_shift_mutation(c2, sessions, cfg, rng)

            c1 = repair_chromosome(c1, sessions, cfg)
            c2 = repair_chromosome(c2, sessions, cfg)

            next_population.append(c1)
            if len(next_population) < cfg.population_size:
                next_population.append(c2)

        population = next_population
        evaluations = [evaluate_chromosome(ind, sessions, cfg, origin_hour) for ind in population]

        gen_best_idx = min(range(len(population)), key=lambda i: evaluations[i].fitness)
        gen_best_eval = evaluations[gen_best_idx]

        if gen_best_eval.fitness < global_best_eval.fitness:
            global_best_chrom = list(population[gen_best_idx])
            global_best_eval = gen_best_eval

        fitness_history.append(global_best_eval.fitness)
        cost_history.append(global_best_eval.total_cost)

    elapsed = time.perf_counter() - start_time
    return GARunResult(
        seed=seed,
        best_chromosome=global_best_chrom,
        best_eval=global_best_eval,
        fitness_history=fitness_history,
        cost_history=cost_history,
        elapsed_seconds=round(elapsed, 4),
    )