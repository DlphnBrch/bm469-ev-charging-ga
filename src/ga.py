"""BM469 için elle yazılmış GA. Önce geçerli plan, ardından düşük fitness tercih edilir."""

import random
import time
from dataclasses import dataclass

from config import ExperimentConfig
from src.data_loader import ChargingSession
from src.simulation import (
    EPSILON,
    EvaluationResult,
    evaluate_chromosome,
    get_valid_start_bounds,
    repair_chromosome,
)


@dataclass
class GARunResult:
    seed: int
    best_chromosome: list[int]
    best_eval: EvaluationResult
    fitness_history: list[float]  # İndeks 0 başlangıç popülasyonudur.
    cost_history: list[float]
    valid_history: list[bool]
    best_generation: int
    elapsed_seconds: float
    elapsed_history: list[float]
    cpu_history: list[float]


def _validate_parameters(cfg: ExperimentConfig) -> None:
    for value in (cfg.population_size, cfg.generations, cfg.tournament_size,
                  cfg.elitism_count, cfg.mutation_max_shift):
        if type(value) is not int:
            raise ValueError("Popülasyon, nesil, turnuva, elit ve kaydırma değerleri tam sayı olmalı.")
    if cfg.population_size < 1 or cfg.generations < 0:
        raise ValueError("Popülasyon pozitif, nesil sayısı sıfır veya pozitif olmalı.")
    if not 1 <= cfg.tournament_size <= cfg.population_size:
        raise ValueError("Turnuva büyüklüğü 1 ile popülasyon büyüklüğü arasında olmalı.")
    if not 0 <= cfg.elitism_count <= cfg.population_size:
        raise ValueError("Elit sayısı 0 ile popülasyon büyüklüğü arasında olmalı.")
    if not 0 <= cfg.crossover_rate <= 1 or not 0 <= cfg.mutation_rate <= 1:
        raise ValueError("Çaprazlama ve mutasyon olasılıkları [0, 1] aralığında olmalı.")
    if cfg.mutation_max_shift < 0:
        raise ValueError("En büyük kaydırma negatif olamaz.")


def _draw_int(rng: random.Random, low: int, high: int) -> int:
    """[0, 1) aralığındaki temel rastgele sayıyı [low, high] aralığına taşı."""
    return low + int(rng.random() * (high - low + 1))


def _copy_genes(chromosome: list[int]) -> list[int]:
    copied = []
    for gene in chromosome:
        copied.append(gene)
    return copied


def _wins(fitness: float, valid: bool, other_fitness: float, other_valid: bool) -> bool:
    """Önce geçerlilik, sonra düşük fitness. Eşitlikte ilk aday korunur."""
    if valid != other_valid:
        return valid
    return fitness < other_fitness - EPSILON


def is_better(candidate: EvaluationResult, incumbent: EvaluationResult) -> bool:
    return _wins(candidate.fitness, candidate.is_valid, incumbent.fitness, incumbent.is_valid)


def _best_index(evaluations: list[EvaluationResult], excluded: list[bool] | None = None) -> int:
    """Elit seçiminde daha önce alınan bireyleri atlayarak tek geçişte en iyiyi bul."""
    best = -1
    for i in range(len(evaluations)):
        if excluded is not None and excluded[i]:
            continue
        if best == -1 or is_better(evaluations[i], evaluations[best]):
            best = i
    if best == -1:
        raise ValueError("Seçilebilecek birey kalmadı.")
    return best


def initialize_population(
    sessions: list[ChargingSession],
    cfg: ExperimentConfig,
    rng: random.Random,
) -> list[list[int]]:
    """Her gen için o aracın izin verilen aralığından bir başlangıç seç."""
    population = []
    for _ in range(cfg.population_size):
        chromosome = []
        for session in sessions:
            first, last = get_valid_start_bounds(session)
            chromosome.append(_draw_int(rng, first, last))
        population.append(repair_chromosome(chromosome, sessions, cfg))
    return population


def tournament_selection(
    population: list[list[int]],
    fitnesses: list[float],
    tournament_size: int,
    rng: random.Random,
    validity: list[bool] | None = None,
) -> list[int]:
    """Kısmi Fisher–Yates ile farklı bireyler çek, turnuvanın kazananını kopyala."""
    size = len(population)
    if not 1 <= tournament_size <= size:
        raise ValueError("Turnuva büyüklüğü popülasyona uygun olmalı.")
    if len(fitnesses) != size or (validity is not None and len(validity) != size):
        raise ValueError("Her birey için bir değerlendirme gerekli.")

    indices = []
    for index in range(size):
        indices.append(index)
    winner = -1
    winner_valid = False
    for i in range(tournament_size):
        # İlk i konum çekilmiş adaylara ait. Sadece kalan bölgeden seç.
        j = _draw_int(rng, i, size - 1)
        indices[i], indices[j] = indices[j], indices[i]
        candidate = indices[i]
        valid = validity is None or validity[candidate]
        if winner == -1 or _wins(fitnesses[candidate], valid, fitnesses[winner], winner_valid):
            winner = candidate
            winner_valid = valid
    return _copy_genes(population[winner])


def single_point_crossover(
    parent1: list[int],
    parent2: list[int],
    crossover_rate: float,
    rng: random.Random,
) -> tuple[list[int], list[int]]:
    """Kesme noktasından itibaren ebeveynlerin genlerini karşılıklı aktar."""
    n = len(parent1)
    if n != len(parent2):
        raise ValueError("Ebeveynlerin gen sayıları eşit olmalı.")
    if n < 2 or rng.random() >= crossover_rate:
        return _copy_genes(parent1), _copy_genes(parent2)

    cut = _draw_int(rng, 1, n - 1)
    child1, child2 = [], []
    for i in range(n):
        if i < cut:
            child1.append(parent1[i])
            child2.append(parent2[i])
        else:
            child1.append(parent2[i])
            child2.append(parent1[i])
    return child1, child2


def time_shift_mutation(
    chromosome: list[int],
    sessions: list[ChargingSession],
    cfg: ExperimentConfig,
    rng: random.Random,
) -> list[int]:
    """Seçilen geni, izin verilen farklı bir başlangıç dilimine kaydır."""
    if len(chromosome) != len(sessions):
        raise ValueError("Her oturum için bir gen gerekli.")
    mutated = _copy_genes(chromosome)
    for i, session in enumerate(sessions):
        if rng.random() >= cfg.mutation_rate:
            continue
        first, last = get_valid_start_bounds(session)
        start = chromosome[i]
        low = start - cfg.mutation_max_shift
        high = start + cfg.mutation_max_shift
        if low < first:
            low = first
        if high > last:
            high = last
        if low >= high:
            continue

        # [low, high] içinden mevcut başlangıcı çıkar. Çekilen değer bu
        # konuma veya sağına denk gelirse bir sonraki dilime geç.
        new_start = _draw_int(rng, low, high - 1)
        if new_start >= start:
            new_start += 1
        mutated[i] = new_start
    return mutated


def apply_elitism(
    population: list[list[int]],
    evaluations: list[EvaluationResult],
    elitism_count: int,
) -> list[list[int]]:
    """Her turda en iyi seçilmemiş bireyi bularak genlerini koru."""
    if len(population) != len(evaluations) or not 0 <= elitism_count <= len(population):
        raise ValueError("Elit sayısı ve değerlendirmeler popülasyonla uyumlu olmalı.")
    selected = [False] * len(population)
    elites = []
    for _ in range(elitism_count):
        index = _best_index(evaluations, selected)
        selected[index] = True
        elites.append(_copy_genes(population[index]))
    return elites


def _next_generation(
    population: list[list[int]],
    evaluations: list[EvaluationResult],
    sessions: list[ChargingSession],
    cfg: ExperimentConfig,
    rng: random.Random,
) -> list[list[int]]:
    next_population = apply_elitism(population, evaluations, cfg.elitism_count)
    fitnesses, validity = [], []
    for result in evaluations:
        fitnesses.append(result.fitness)
        validity.append(result.is_valid)

    while len(next_population) < cfg.population_size:
        parent1 = tournament_selection(population, fitnesses, cfg.tournament_size, rng, validity)
        parent2 = tournament_selection(population, fitnesses, cfg.tournament_size, rng, validity)
        children = single_point_crossover(parent1, parent2, cfg.crossover_rate, rng)
        for child in children:
            if len(next_population) == cfg.population_size:
                break
            mutated = time_shift_mutation(child, sessions, cfg, rng)
            next_population.append(repair_chromosome(mutated, sessions, cfg))
    return next_population


def run_genetic_algorithm(
    sessions: list[ChargingSession],
    cfg: ExperimentConfig,
    seed: int,
    origin_hour: float = 0.0,
) -> GARunResult:
    """Başlangıçtan son nesle kadar bulunan en iyi planı ve geçmişini tut."""
    _validate_parameters(cfg)
    if not sessions:
        raise ValueError("GA için en az bir oturum gerekli.")
    start_time = time.perf_counter()
    start_cpu = time.process_time()
    rng = random.Random(seed)
    population = initialize_population(sessions, cfg, rng)
    fitness_history, cost_history, valid_history = [], [], []
    elapsed_history, cpu_history = [], []
    best_eval = None

    for generation in range(cfg.generations + 1):
        evaluations = []
        for chromosome in population:
            evaluations.append(evaluate_chromosome(chromosome, sessions, cfg, origin_hour))

        index = _best_index(evaluations)
        if best_eval is None or is_better(evaluations[index], best_eval):
            best_eval = evaluations[index]
            best_chromosome = _copy_genes(population[index])
            best_generation = generation

        fitness_history.append(best_eval.fitness)
        cost_history.append(best_eval.total_cost)
        valid_history.append(best_eval.is_valid)
        # Aynı koşuyu farklı nesillerde durdursaydık geçen süreyi kaydet.
        elapsed_history.append(time.perf_counter() - start_time)
        cpu_history.append(time.process_time() - start_cpu)
        if generation < cfg.generations:
            population = _next_generation(population, evaluations, sessions, cfg, rng)

    return GARunResult(
        seed=seed,
        best_chromosome=best_chromosome,
        best_eval=best_eval,
        fitness_history=fitness_history,
        cost_history=cost_history,
        valid_history=valid_history,
        best_generation=best_generation,
        elapsed_seconds=round(elapsed_history[-1], 4),
        elapsed_history=elapsed_history,
        cpu_history=cpu_history,
    )
