"""A minimal Boids simulation.

This implementation uses only the Python standard library.  It
creates a set of boids in a 2‑D box and updates them according to the
classic Boids rules: separation, alignment and cohesion.

The simulation runs for a fixed number of steps and prints the
position of each boid at each step.  No rendering library is
required, so the code works in any environment.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List

# --- Configuration -------------------------------------------------------

NUM_BOIDS = 10          # number of boids
BOX_SIZE = 100.0        # size of the 2D box (0 .. BOX_SIZE in both axes)
MAX_SPEED = 5.0         # maximum speed
MAX_FORCE = 0.05        # maximum steering force
NEIGHBOR_RADIUS = 15.0  # radius to consider other boids as neighbors
SEPARATION_WEIGHT = 1.5
ALIGNMENT_WEIGHT = 1.0
COHESION_WEIGHT = 1.0

# --- Data structures -----------------------------------------------------

@dataclass
class Vector2:
    x: float
    y: float

    def add(self, other: "Vector2") -> None:
        self.x += other.x
        self.y += other.y

    def sub(self, other: "Vector2") -> None:
        self.x -= other.x
        self.y -= other.y

    def mult(self, n: float) -> None:
        self.x *= n
        self.y *= n

    def div(self, n: float) -> None:
        if n != 0:
            self.x /= n
            self.y /= n

    def mag(self) -> float:
        return math.hypot(self.x, self.y)

    def set_mag(self, m: float) -> None:
        current = self.mag()
        if current > 0:
            self.mult(m / current)

    def limit(self, max_val: float) -> None:
        if self.mag() > max_val:
            self.set_mag(max_val)

    def distance(self, other: "Vector2") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def copy(self) -> "Vector2":
        return Vector2(self.x, self.y)

    def __repr__(self) -> str:
        return f"({self.x:.2f}, {self.y:.2f})"


@dataclass
class Boid:
    pos: Vector2
    vel: Vector2
    acc: Vector2

    def __post_init__(self) -> None:
        self.acc = Vector2(0.0, 0.0)

    def update(self) -> None:
        self.vel.add(self.acc)
        self.vel.limit(MAX_SPEED)
        self.pos.add(self.vel)
        self.acc = Vector2(0.0, 0.0)  # reset acceleration
        self._wrap_around()

    def _wrap_around(self) -> None:
        # Simple toroidal space
        if self.pos.x < 0:
            self.pos.x += BOX_SIZE
        elif self.pos.x > BOX_SIZE:
            self.pos.x -= BOX_SIZE
        if self.pos.y < 0:
            self.pos.y += BOX_SIZE
        elif self.pos.y > BOX_SIZE:
            self.pos.y -= BOX_SIZE

    def apply_force(self, force: Vector2) -> None:
        self.acc.add(force)

    def __repr__(self) -> str:
        return f"Boid(pos={self.pos}, vel={self.vel})"


# --- Boids rules --------------------------------------------------------


def separation(boid: Boid, boids: List[Boid]) -> Vector2:
    steer = Vector2(0.0, 0.0)
    count = 0
    for other in boids:
        if other is boid:
            continue
        d = boid.pos.distance(other.pos)
        if 0 < d < NEIGHBOR_RADIUS:
            diff = boid.pos.copy()
            diff.sub(other.pos)
            diff.div(d)  # weight by distance
            steer.add(diff)
            count += 1
    if count > 0:
        steer.div(count)
    if steer.mag() > 0:
        steer.set_mag(MAX_SPEED)
        steer.sub(boid.vel)
        steer.limit(MAX_FORCE)
    return steer


def alignment(boid: Boid, boids: List[Boid]) -> Vector2:
    sum_vel = Vector2(0.0, 0.0)
    count = 0
    for other in boids:
        if other is boid:
            continue
        d = boid.pos.distance(other.pos)
        if 0 < d < NEIGHBOR_RADIUS:
            sum_vel.add(other.vel)
            count += 1
    if count > 0:
        sum_vel.div(count)
        sum_vel.set_mag(MAX_SPEED)
        steer = sum_vel.copy()
        steer.sub(boid.vel)
        steer.limit(MAX_FORCE)
        return steer
    return Vector2(0.0, 0.0)


def cohesion(boid: Boid, boids: List[Boid]) -> Vector2:
    sum_pos = Vector2(0.0, 0.0)
    count = 0
    for other in boids:
        if other is boid:
            continue
        d = boid.pos.distance(other.pos)
        if 0 < d < NEIGHBOR_RADIUS:
            sum_pos.add(other.pos)
            count += 1
    if count > 0:
        sum_pos.div(count)
        return seek(boid, sum_pos)
    return Vector2(0.0, 0.0)


def seek(boid: Boid, target: Vector2) -> Vector2:
    desired = target.copy()
    desired.sub(boid.pos)
    desired.set_mag(MAX_SPEED)
    steer = desired.copy()
    steer.sub(boid.vel)
    steer.limit(MAX_FORCE)
    return steer


# --- Simulation loop ---------------------------------------------------


def initialize_boids(n: int) -> List[Boid]:
    boids: List[Boid] = []
    for _ in range(n):
        pos = Vector2(random.uniform(0, BOX_SIZE), random.uniform(0, BOX_SIZE))
        angle = random.uniform(0, 2 * math.pi)
        vel = Vector2(math.cos(angle), math.sin(angle))
        vel.mult(random.uniform(1, MAX_SPEED))
        boids.append(Boid(pos=pos, vel=vel, acc=Vector2(0.0, 0.0)))
    return boids


def run_simulation(steps: int = 10) -> None:
    boids = initialize_boids(NUM_BOIDS)
    for step in range(steps):
        print(f"\nStep {step + 1}")
        for boid in boids:
            # compute forces
            sep = separation(boid, boids)
            ali = alignment(boid, boids)
            coh = cohesion(boid, boids)
            # weight the forces
            sep.mult(SEPARATION_WEIGHT)
            ali.mult(ALIGNMENT_WEIGHT)
            coh.mult(COHESION_WEIGHT)
            boid.apply_force(sep)
            boid.apply_force(ali)
            boid.apply_force(coh)
        # update positions
        for boid in boids:
            boid.update()
        # output positions
        for idx, boid in enumerate(boids, 1):
            print(f"Boid {idx}: pos={boid.pos} vel={boid.vel}")


if __name__ == "__main__":
    run_simulation(steps=5)
