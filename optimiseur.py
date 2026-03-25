from scipy.optimize import minimize
import numpy as np

# Fonction objectif : f(x1, x2) = x1² - 2*x2
def f(x):
    x1, x2 = x
    return x1**2 - 2*x2

# Bornes : x1 ∈ [-5, 5], x2 ∈ [-5, 5]
bounds = [(-5, 5), (-5, 5)]

# Point de départ initial
x0 = [2.0, -1.0]

# Optimisation avec L-BFGS-B (méthode qui gère les bornes)
result = minimize(f, x0, method='L-BFGS-B', bounds=bounds,
                  options={'ftol': 1e-9, 'gtol': 1e-6})

print(f"Succès        : {result.success}")
print(f"x1 optimal    : {result.x[0]:.6f}")
print(f"x2 optimal    : {result.x[1]:.6f}")
print(f"f(x1, x2) min : {result.fun:.6f}")
