import Mathlib.Combinatorics.SimpleGraph.Basic
import Mathlib.Data.Finset.Card
import Mathlib.Data.Finset.Powerset
import Mathlib.Data.Fintype.Fin

/-! Private finite witness for WADS 2025, Lemma 16. The prefix order is
r, b, c, q, p. The graph has the four-cycle r-b-q-c-r and leaf p at r. -/

namespace ChordalBipartiteExtension

abbrev Vertex := Fin 5
abbrev Vertices := Finset Vertex
abbrev Hypergraph := Finset Vertices

def r : Vertex := 0
def b : Vertex := 1
def c : Vertex := 2
def q : Vertex := 3
def p : Vertex := 4

def openNeighborhood (x : Vertex) : Vertices :=
  if x = r then {b, c, p}
  else if x = b ∨ x = c then {r, q}
  else if x = q then {b, c}
  else {r}

abbrev Adj (x y : Vertex) : Prop := y ∈ openNeighborhood x

theorem adjacency_symmetric : ∀ x y : Vertex, Adj x y → Adj y x := by decide
theorem adjacency_irreflexive : ∀ x : Vertex, ¬ Adj x x := by decide

def graph : SimpleGraph Vertex where
  Adj := Adj
  symm := ⟨fun {x y} h => adjacency_symmetric x y h⟩
  loopless := ⟨adjacency_irreflexive⟩

def inFirstPart (v : Vertex) : Bool := v = r ∨ v = q

theorem edge_crosses_partition :
    ∀ x y : Vertex, Adj x y → inFirstPart x ≠ inFirstPart y := by decide

def Bipartite (g : SimpleGraph Vertex) : Prop :=
  ∃ partition : Vertex → Bool, ∀ x y, g.Adj x y → partition x ≠ partition y

theorem graph_bipartite : Bipartite graph :=
  ⟨inFirstPart, edge_crosses_partition⟩

abbrev CyclicNeighbors {n : ℕ} (i j : Fin n) : Prop :=
  i.val = (j.val + 1) % n ∨ j.val = (i.val + 1) % n

def LongInducedCycle : Prop :=
  ∃ n : ℕ, 4 < n ∧ ∃ f : Fin n ↪ Vertex,
    ∀ i j, graph.Adj (f i) (f j) ↔ CyclicNeighbors i j

theorem no_long_induced_cycle : ¬ LongInducedCycle := by
  rintro ⟨n, hn, f, hcycle⟩
  have hcard := Fintype.card_le_of_injective f f.injective
  simp only [Fintype.card_fin] at hcard
  have hn5 : n = 5 := by omega
  subst n
  have hsurj : Function.Surjective f :=
    Finite.surjective_of_injective f.injective
  obtain ⟨i, hi⟩ := hsurj p
  let prev : Fin 5 := ⟨(i.val + 4) % 5, by omega⟩
  let next : Fin 5 := ⟨(i.val + 1) % 5, by omega⟩
  have hprev : CyclicNeighbors i prev := by
    left
    change i.val = ((i.val + 4) % 5 + 1) % 5
    omega
  have hnext : CyclicNeighbors i next := Or.inr rfl
  have hdistinct : prev ≠ next := by
    intro h
    have hvals := congrArg Fin.val h
    change (i.val + 4) % 5 = (i.val + 1) % 5 at hvals
    omega
  have hAdjPrev := (hcycle i prev).2 hprev
  have hAdjNext := (hcycle i next).2 hnext
  change Adj (f i) (f prev) at hAdjPrev
  change Adj (f i) (f next) at hAdjNext
  rw [hi] at hAdjPrev hAdjNext
  have hp : ∀ x : Vertex, Adj p x → x = r := by decide
  exact hdistinct (f.injective ((hp _ hAdjPrev).trans (hp _ hAdjNext).symm))

def prefixVertices (size : ℕ) : Vertices :=
  Finset.univ.filter fun v => v.val < size

def prefixNeighbors (size : ℕ) (v : Vertex) : Vertices :=
  openNeighborhood v ∩ prefixVertices size

abbrev WeakSimplicialInPrefix (v : Vertex) : Prop :=
  ∀ x y : Vertex,
    x ∈ prefixNeighbors (v.val + 1) v →
    y ∈ prefixNeighbors (v.val + 1) v →
    ¬ Adj x y ∧
    (prefixNeighbors (v.val + 1) x ⊆ prefixNeighbors (v.val + 1) y ∨
      prefixNeighbors (v.val + 1) y ⊆ prefixNeighbors (v.val + 1) x)

theorem order_weak_simplicial :
    ∀ v : Vertex, WeakSimplicialInPrefix v := by decide

def closedNeighborhood (v : Vertex) : Vertices :=
  insert v (openNeighborhood v)

def neighborhoodHypergraph : Hypergraph :=
  Finset.univ.image closedNeighborhood

/-- In the source's induced hypergraph an edge is kept whole if it lies
inside the prefix. Edges are never intersected with the prefix. -/
def induced (size : ℕ) : Hypergraph :=
  neighborhoodHypergraph.filter fun e => e ⊆ prefixVertices size

abbrev Hits (selected : Vertices) (edge : Vertices) : Prop :=
  (selected ∩ edge).Nonempty

abbrev Transversal (h : Hypergraph) (selected : Vertices) : Prop :=
  ∀ edge ∈ h, Hits selected edge

abbrev MinimalTransversal (h : Hypergraph) (selected : Vertices) : Prop :=
  Transversal h selected ∧
    ∀ smaller ∈ selected.powerset, smaller ≠ selected → ¬ Transversal h smaller

def extension (size : ℕ) (parent : Vertices) : Hypergraph :=
  (induced size).filter fun edge => ¬ Hits parent edge

abbrev HasPrivateEdge (h : Hypergraph) (selected : Vertices) (v : Vertex) : Prop :=
  ∃ edge ∈ h, selected ∩ edge = {v}

def orderedVertices : List Vertex := [r, b, c, q, p]

def parentStep (h : Hypergraph) (selected : Vertices) : Vertices :=
  match orderedVertices.find? (fun v => decide (v ∈ selected ∧ ¬ HasPrivateEdge h selected v)) with
  | none => selected
  | some v => selected.erase v

def parentAfter (h : Hypergraph) : ℕ → Vertices → Vertices
  | 0, selected => selected
  | moves + 1, selected => parentAfter h moves (parentStep h selected)

def parent (h : Hypergraph) (selected : Vertices) : Vertices :=
  parentAfter h 5 selected

def blue (new : Vertex) (h : Hypergraph) : Vertices :=
  (openNeighborhood new).filter fun v => closedNeighborhood v ∈ h

def red (new : Vertex) (h : Hypergraph) : Vertices :=
  (h.biUnion id) \ blue new h

def distanceTwo (new : Vertex) : Vertices :=
  Finset.univ.filter fun v =>
    v ≠ new ∧ ¬ Adj new v ∧ ∃ mid : Vertex, Adj new mid ∧ Adj mid v

abbrev FourFamilies (new : Vertex) (h : Hypergraph) (redSet selected : Vertices) : Prop :=
  selected = {new} ∨
    (selected ⊆ blue new h ∧ selected = blue new h) ∨
    (selected ⊆ redSet ∧ selected.card ≤ 2) ∨
    ∃ v ∈ distanceTwo new, selected = insert v (blue new h \ openNeighborhood v)

def witness : Vertices := {r, b}
def criticalExtension : Hypergraph := extension 4 ∅

theorem critical_prefix_and_color_sets :
    induced 3 = ∅ ∧ induced 4 = {{q, b, c}, {r, q, b}, {r, q, c}} ∧
    criticalExtension = induced 4 ∧
    blue q criticalExtension = {b, c} ∧ red q criticalExtension = {r, q} ∧
    distanceTwo q = {r} := by decide

theorem minimal_extension_and_parent :
    q.val = 3 ∧ witness ⊆ prefixVertices 4 ∧
    MinimalTransversal (induced 3) ∅ ∧
    MinimalTransversal criticalExtension witness ∧
    MinimalTransversal (induced 4) witness ∧
    HasPrivateEdge criticalExtension witness r ∧
    HasPrivateEdge criticalExtension witness b ∧
    parentStep (induced 3) witness = {b} ∧
    parentStep (induced 3) {b} = ∅ ∧
    parentStep (induced 3) ∅ = ∅ ∧
    parent (induced 3) witness = ∅ := by decide

theorem four_families_excluded :
    ¬ FourFamilies q criticalExtension (red q criticalExtension) witness ∧
    ¬ FourFamilies q criticalExtension ((red q criticalExtension).erase q) witness := by decide

theorem lemma16_counterexample :
    Bipartite graph ∧ ¬ LongInducedCycle ∧
    (∀ v : Vertex, WeakSimplicialInPrefix v) ∧
    q.val = 3 ∧ criticalExtension ≠ ∅ ∧ witness ⊆ prefixVertices 4 ∧
    MinimalTransversal (induced 3) ∅ ∧
    MinimalTransversal criticalExtension witness ∧
    MinimalTransversal (induced 4) witness ∧
    parent (induced 3) witness = ∅ ∧
    ¬ FourFamilies q criticalExtension (red q criticalExtension) witness := by
  exact ⟨graph_bipartite, no_long_induced_cycle, order_weak_simplicial, by decide⟩

theorem lemma16_coverage_false :
    ¬ ∀ selected : Vertices, MinimalTransversal criticalExtension selected →
        FourFamilies q criticalExtension (red q criticalExtension) selected := by
  intro coverage
  have hminimal : MinimalTransversal criticalExtension witness := by decide
  exact four_families_excluded.1 (coverage witness hminimal)

#print axioms ChordalBipartiteExtension.adjacency_symmetric
#print axioms ChordalBipartiteExtension.adjacency_irreflexive
#print axioms ChordalBipartiteExtension.edge_crosses_partition
#print axioms ChordalBipartiteExtension.graph_bipartite
#print axioms ChordalBipartiteExtension.no_long_induced_cycle
#print axioms ChordalBipartiteExtension.order_weak_simplicial
#print axioms ChordalBipartiteExtension.critical_prefix_and_color_sets
#print axioms ChordalBipartiteExtension.minimal_extension_and_parent
#print axioms ChordalBipartiteExtension.four_families_excluded
#print axioms ChordalBipartiteExtension.lemma16_counterexample
#print axioms ChordalBipartiteExtension.lemma16_coverage_false

end ChordalBipartiteExtension
