#
# ENSICAEN
# École Nationale Supérieure d'Ingénieurs de Caen
# 6 Boulevard Maréchal Juin
# F-14050 Caen Cedex France
#
# Artificial Intelligence 2I1AE1
#

#
# @file agents.py
#
# @author Régis Clouard.
#

from __future__ import print_function
import random
import copy
import sys
import utils

class Agent:
    """
    The base class for various flavors of the agent.
    This an implementation of the Strategy design pattern.
    """
    isLearningAgent = False

    def init( self, gridSize ):
        raise Exception("Invalid Agent class, init() not implemented")

    def think( self, percept, action, score, isTraining = False ):
        raise Exception("Invalid Agent class, think() not implemented")

def pause( text):
    if sys.version_info.major >= 3:
        input(text)
    else:
        raw_input(text)

class DummyAgent( Agent ):
    """
    An example of simple knight brain: acts randomly...
    """

    def init( self, gridSize ):
        pass

    def think( self, percept, action, score, isTraining = False ):
        return random.choice(['shoot', 'grab', 'left', 'right', 'forward', 'forward'])


class HumanAgent( Agent ):
    """
    Game version using keyboard to control the agent
    """
 
    def init( self, gridSize ):
        self.state = State(gridSize)
        self.isStarted = False

    def think( self, percept, action, score ):
        """
        Returns the best action regarding the current state of the game.
        Available actions are ['left', 'right', 'forward', 'shoot', 'grab', 'climb'].
        """
        if not self.isStarted:
            self.isStarted = True
            return GRAB
        else:
            self.state.updateStateFromPercepts(percept, score)
            self.state.printWorld()
            key = input("Choose action (l, r, f, s, g, c) ? ")
            if key=='r': action = RIGHT
            elif key=='f': action = FORWARD
            elif key=='c': action = CLIMB
            elif key=='s': action = SHOOT
            elif key=='g': action = GRAB
            else: action = LEFT
            self.state.updateStateFromAction(action)
            return action

#######
####### Exercise: Rational Agent
#######
class RationalAgent( Agent ):
    """
    Your smartest knight brain.
    """
 
    def init( self, gridSize ):
        self.state = State(gridSize)
        self.knowledge = KnowledgeBase(gridSize)
        self.hasArrow = True
        self.lastShot = None # (x, y, direction) of the shot made at the previous step

    def think( self, percept, action, score ):
        """
        Returns the best action regarding the current state of the game.
        Available actions are ['left', 'right', 'forward', 'shoot', 'grab', 'climb'].
        """
        # RATIONAL-AGENT (lecture 01):
        # state <- UPDATE-STATE-FROM-PERCEPTS(state, percept)
        if self.lastShot is not None:
            (x, y, direction) = self.lastShot
            self.knowledge.registerShot(x, y, direction, percept.scream)
            self.lastShot = None
        self.knowledge.observe((self.state.posx, self.state.posy), percept)
        # action <- CHOOSE-BEST-ACTION(state)
        action = self.chooseBestAction(percept)
        # state <- UPDATE-STATE-FROM-ACTION(state, action)
        self.state.updateStateFromAction(action)
        return action

    # Decision parameters
    START_CELL = (1, 1)
    OGRE_REWARD = 500   # Hunting is worth it only if it costs less than the reward
    DEATH_COST = 1500   # -1000 for dying and the +500 of the completed quest are lost
    MAX_RISK = 0.3      # Highest accepted probability of death (see the report)

    def chooseBestAction( self, percept ):
        """
        Returns the next action, by decreasing priority:
        grab the gold, shoot the ogre, explore a safe cell,
        take a calculated risk, go back home and climb.
        """
        start = (self.state.posx, self.state.posy, self.state.direction)
        if percept.glitter and not self.state.goldIsGrabbed:
            return GRAB
        plan = self.planHunting(start)
        if plan is not None:
            if len(plan) == 0:
                self.hasArrow = False
                self.lastShot = start
                return SHOOT
            return plan[0]
        if not self.state.goldIsGrabbed:
            plan = self.planExploration(start)
            if plan:
                return plan[0]
            plan = self.planRisk(start)
            if plan:
                return plan[0]
        return self.planReturn(start)

    #######
    ####### Plans
    #######
    def planHunting( self, start ):
        """
        Returns the plan that leads to a shooting position covering every
        possible ogre cell, or None if there is no such position or if the
        plan costs more than the reward.
        """
        knowledge = self.knowledge
        if not (knowledge.ogreAlive and self.hasArrow and knowledge.ogreCandidates):
            return None
        goals = self.shootingStates()
        if not goals:
            return None
        plan = self.search(start, knowledge.safe,
                           lambda state: state in goals,
                           lambda x, y: 0)
        if plan is None or len(plan) >= self.OGRE_REWARD:
            return None
        return plan

    def planExploration( self, start ):
        """ Returns the plan to the nearest safe cell not yet visited. """
        knowledge = self.knowledge
        targets = knowledge.safe - knowledge.visited
        if not targets:
            return None
        return self.search(start, knowledge.safe,
                           lambda state: (state[0], state[1]) in targets,
                           lambda x, y: min(manhattanDistance((x, y), target) for target in targets))

    def planRisk( self, start ):
        """
        Utility-based choice (lectures 01 and 07) when no safe cell is left:
        EU(cell) = - P(death) * DEATH_COST - cost(plan).
        Returns the plan to the frontier cell with the best expected utility,
        among the cells whose probability of death is at most MAX_RISK.
        """
        knowledge = self.knowledge
        bestPlan, bestUtility = None, None
        for cell, pitProbability in knowledge.pitProbabilities().items():
            deathProbability = min(1.0, pitProbability + knowledge.ogreProbability(cell))
            if deathProbability > self.MAX_RISK:
                continue
            plan = self.search(start, knowledge.safe | set([cell]),
                               lambda state, goal = cell: (state[0], state[1]) == goal,
                               lambda x, y, goal = cell: manhattanDistance((x, y), goal))
            if not plan:
                continue
            utility = - deathProbability * self.DEATH_COST - len(plan)
            if bestUtility is None or utility > bestUtility:
                bestPlan, bestUtility = plan, utility
        return bestPlan

    def planReturn( self, start ):
        """ Returns the next action to go back to the start cell, then climbs. """
        if (start[0], start[1]) == self.START_CELL:
            return CLIMB
        plan = self.search(start, self.knowledge.safe,
                           lambda state: (state[0], state[1]) == self.START_CELL,
                           lambda x, y: manhattanDistance((x, y), self.START_CELL))
        if plan:
            return plan[0]
        return CLIMB

    #######
    ####### A* search (lecture 04)
    #######
    def search( self, start, allowedCells, isGoal, heuristic ):
        """
        A* search in the state space (x, y, direction).
        Every action (forward, left, right) costs 1, so the Manhattan
        distance is an admissible heuristic.
        Returns the plan as a list of actions, or None if there is no solution.
        """
        open_list = utils.PriorityQueue()
        open_list.push((start, []), heuristic(start[0], start[1]))
        best_cost = {start: 0} # g(n) of the best known path to each state
        while not open_list.isEmpty():
            (current_state, plan), priority = open_list.pop()
            # Check if we have reached the goal (when the state is removed)
            if isGoal(current_state):
                return plan
            # Add the successors (one step longer)
            for action in (FORWARD, LEFT, RIGHT):
                next_state = self.successor(current_state, action, allowedCells)
                if next_state is None:
                    continue
                cost = len(plan) + 1
                if next_state in best_cost and best_cost[next_state] <= cost:
                    continue
                best_cost[next_state] = cost
                open_list.push((next_state, plan + [action]), cost + heuristic(next_state[0], next_state[1]))
        return None # No solution

    def successor( self, state, action, allowedCells ):
        """ Returns the state reached by the action, or None if the move is not allowed. """
        (x, y, direction) = state
        if action == LEFT:
            return (x, y, (direction + 3) % 4)
        if action == RIGHT:
            return (x, y, (direction + 1) % 4)
        (nextX, nextY) = self.state.getForwardPosition(x, y, direction)
        if (nextX, nextY) in allowedCells:
            return (nextX, nextY, direction)
        return None

    def shootingStates( self ):
        """ Returns the safe states (x, y, direction) whose shot covers every possible ogre cell. """
        knowledge = self.knowledge
        states = set()
        for (x, y) in knowledge.safe:
            for direction in range(4):
                if knowledge.ogreCandidates <= knowledge.cellsOnLine(x, y, direction):
                    states.add((x, y, direction))
        return states

def manhattanDistance( cell1, cell2 ):
    return abs(cell1[0] - cell2[0]) + abs(cell1[1] - cell2[1])

#######
####### Knowledge base of the Rational Agent
#######
class KnowledgeBase():
    """
    What the agent knows about the cave, deduced from the percepts.
    """
    PIT_PROBABILITY = 0.08  # Prior probability of a pit (given in the subject)
    MAX_COMPONENT_SIZE = 16 # Bigger CSP components are not enumerated

    def __init__( self, gridSize ):
        self.size = gridSize
        self.visited = set()
        self.breeze = {}
        self.stench = {}
        self.safe = set()
        self.ogreCandidates = set() # Cells that may contain the ogre
        self.ogreAlive = True
        self.ogreExcluded = set()   # Cells crossed by a shot without scream

    def observe( self, cell, percept ):
        """ Records the percepts of the current cell and updates the deductions. """
        self.visited.add(cell)
        self.breeze[cell] = percept.breeze
        self.stench[cell] = percept.stench
        self.updateOgreCandidates()
        self.updateSafeCells()

    def registerShot( self, x, y, direction, scream ):
        """ A scream means the ogre is dead; otherwise, it is not on the arrow line. """
        if scream:
            self.ogreAlive = False
        else:
            self.ogreExcluded |= self.cellsOnLine(x, y, direction)
        self.updateOgreCandidates()
        self.updateSafeCells()

    def isInside( self, cell ):
        return 1 <= cell[0] <= self.size - 2 and 1 <= cell[1] <= self.size - 2

    def neighbors( self, cell ):
        (x, y) = cell
        cells = [(x + dx, y + dy) for (dx, dy) in [(-1, 0), (1, 0), (0, -1), (0, 1)]]
        return [c for c in cells if self.isInside(c)]

    def cellsOnLine( self, x, y, direction ):
        """ Returns the cells crossed by an arrow shot from (x, y). """
        cells = set()
        (dx, dy) = DIRECTION_TABLE[direction]
        (cx, cy) = (x + dx, y + dy)
        while self.isInside((cx, cy)):
            cells.add((cx, cy))
            (cx, cy) = (cx + dx, cy + dy)
        return cells

    def updateOgreCandidates( self ):
        """
        A cell may contain the ogre iff it is consistent with every stench
        percept: stench(v) <=> the cell is adjacent to v.
        """
        self.ogreCandidates = set()
        if not self.ogreAlive:
            return
        for x in range(1, self.size - 1):
            for y in range(1, self.size - 1):
                cell = (x, y)
                if cell in self.visited or cell in self.ogreExcluded or cell == (1, 1):
                    continue
                if all(self.stench[v] == (manhattanDistance(cell, v) == 1) for v in self.visited):
                    self.ogreCandidates.add(cell)

    def updateSafeCells( self ):
        """ Safe = visited, or next to a visited cell without breeze and not a possible ogre cell. """
        self.safe = set(self.visited)
        for v in self.visited:
            if not self.breeze[v]:
                for cell in self.neighbors(v):
                    if cell not in self.ogreCandidates:
                        self.safe.add(cell)

    def ogreProbability( self, cell ):
        """ The ogre is placed uniformly among the possible cells. """
        if self.ogreAlive and cell in self.ogreCandidates:
            return 1.0 / len(self.ogreCandidates)
        return 0.0

    def frontier( self ):
        """ Unknown cells adjacent to a visited cell. """
        return set(cell for v in self.visited for cell in self.neighbors(v) if cell not in self.visited)

    #######
    ####### Pit locations as a CSP (lecture 05)
    #######
    def pitProbabilities( self ):
        """
        - variables: unsafe frontier cells that may contain a pit,
        - domains: {0, 1} (no pit, pit),
        - constraints: breeze(v) <=> at least one pit in the neighborhood of v.
        All the solutions are enumerated by recursive backtracking, and each
        solution is weighted by its prior probability p^k (1 - p)^(n - k).
        Returns {cell: P(pit)} for every unsafe frontier cell.
        """
        unsafe = [cell for cell in self.frontier() if cell not in self.safe]
        # A cell next to a visited cell without breeze cannot be a pit
        # (it is unsafe only because the ogre may be there).
        noPit = set(cell for v in self.visited if not self.breeze[v] for cell in self.neighbors(v))
        variables = [cell for cell in unsafe if cell not in noPit]
        constraints = [set(cell for cell in self.neighbors(v) if cell in variables)
                       for v in self.visited if self.breeze[v]]
        probabilities = dict((cell, 0.0) for cell in unsafe if cell in noPit)
        for component in self.independentComponents(variables, constraints):
            related = [constraint for constraint in constraints if constraint & component]
            probabilities.update(self.solveComponent(sorted(component), related))
        return probabilities

    def independentComponents( self, variables, constraints ):
        """ Splits the CSP into independent subproblems (no shared constraint). """
        components = []
        remaining = set(variables)
        while remaining:
            component = set([remaining.pop()])
            changed = True
            while changed:
                changed = False
                for constraint in constraints:
                    if constraint & component and not constraint <= component:
                        component |= constraint
                        changed = True
            remaining -= component
            components.append(component)
        return components

    def solveComponent( self, variables, constraints ):
        """ Returns {cell: P(pit)} for one independent subproblem. """
        if len(variables) > self.MAX_COMPONENT_SIZE:
            return dict((cell, 0.5) for cell in variables) # Unknown
        totals = {'all': 0.0}
        pitWeights = dict((cell, 0.0) for cell in variables)
        self.recursiveBacktracking(variables, constraints, {}, 1.0, totals, pitWeights)
        if totals['all'] == 0:
            return dict((cell, 1.0) for cell in variables)
        return dict((cell, pitWeights[cell] / totals['all']) for cell in variables)

    def recursiveBacktracking( self, variables, constraints, assignment, weight, totals, pitWeights ):
        """ RECURSIVE-BACKTRACKING (lecture 05) that enumerates every solution. """
        # if assignment is complete then record the solution
        if len(assignment) == len(variables):
            totals['all'] += weight
            for cell, value in assignment.items():
                if value == 1:
                    pitWeights[cell] += weight
            return
        variable = variables[len(assignment)]
        for value in (0, 1):
            assignment[variable] = value
            # if value is consistent with assignment given the constraints then recurse
            if self.isConsistent(constraints, assignment):
                probability = self.PIT_PROBABILITY if value == 1 else 1 - self.PIT_PROBABILITY
                self.recursiveBacktracking(variables, constraints, assignment,
                                           weight * probability, totals, pitWeights)
            # remove {var = value} from assignment
            del assignment[variable]

    def isConsistent( self, constraints, assignment ):
        """ A breeze constraint is violated when all its cells are assigned without any pit. """
        for constraint in constraints:
            if all(cell in assignment for cell in constraint) and not any(assignment[cell] == 1 for cell in constraint):
                return False
        return True
        
#######
####### Exercise: Learning Agent
#######
class LearningAgent( Agent ):
    """
    Your smartest knight brain.
    """
    isLearningAgent = True
    
    def init( self, gridSize ):

        self.state = State(gridSize)
        " *** YOUR CODE HERE ***"

    def think( self, percept, action, score, isTraining ):
        """
        Returns the best action regarding the current state of the game.
        Available actions are ['left', 'right', 'forward', 'shoot', 'grab', 'climb'].
        """
        " *** YOUR CODE HERE ***"

#######
####### Exercise: Environment
#######

WALL='#'
UNKNOWN='?'
OGREP='w'
OGRE='W'
PITP='p'
PIT='P'
OGREPITP='x'
SAFE=' '
VISITED='.'
GOLD='G'

RIGHT  ='right'
LEFT = 'left'
FORWARD = 'forward'
CLIMB = 'climb'
SHOOT = 'shoot'
GRAB = 'grab'

DIRECTION_TABLE = [(0, -1), (1, 0), (0, 1), (-1, 0)] # North, East, South, West

class State():
    def __init__( self, gridSize ):
        self.size = gridSize
        self.worldmap = [[((y in [0, gridSize - 1] or  x in [0, gridSize - 1]) and WALL) or UNKNOWN
                          for x in range(gridSize) ] for y in range(gridSize)]
        self.direction = 1
        self.posx = 1
        self.posy = 1
        self.action = 'left'
        self.setCell(self.posx, self.posy, VISITED)
        self.ogreIsKilled = False
        self.goldIsGrabbed = False
        self.ogreLocation = None
        self.arrowInventory = 1
        self.score = 0
        " *** YOUR CODE HERE ***"

    def printWorld( self ):
        """
        For debugging purpose.
        """
        for y in range(self.size):
            for x in range(self.size):
                if self.posx == x and self.posy == y:
                    print(self.__agentAvatar(), end=' ')
                else:
                    print(self.getCell(x, y) + " ", end=' ')
            print()

    def __agentAvatar( self ):
        if self.direction == 0:
            return "^"
        elif self.direction == 1:
            return ">"
        elif self.direction == 2:
            return "v"
        else:
            return "<"

    def getCell( self, x, y ):
        return self.worldmap[x][y]

    def setCell( self, x, y, value ):
        self.worldmap[x][y] = value

    def getCellNeighbors( self, x, y ):
        return [(x + dx, y + dy) for (dx,dy) in DIRECTION_TABLE]
    
    def getForwardPosition( self, x, y, direction ):
        (dx, dy) = DIRECTION_TABLE[direction]
        return (x + dx, y + dy)

    def fromDirectionToAction( self, direction ):
        if direction == self.direction:
            return FORWARD
        elif direction == (self.direction + 1) % 4:
            return RIGHT
        elif direction == (self.direction + 2) % 4:
            return RIGHT
        else:
            return LEFT

    def canGoForward(self):
        x1, y1 = self.getForwardPosition(self.posx, self.posy, self.direction)
        square = self.getCell(x1, y1)
        return square != WALL

    def isGoal(self):
        return (self.posx, self.posy) == (1,1) and self.goldIsGrabbed

    def updateStateFromPercepts( self, percept, score ):
        """
        Updates the current environment with regards to the percept information.
        """
        self.score = score;

        # Update neighbours
        self.setCell(self.posx, self.posy, VISITED)

        # Update location of Pits and Ogre
        for (x, y) in self.getCellNeighbors(self.posx, self.posy):
            square = self.getCell(x, y)
            if square == WALL or square == VISITED or square == SAFE or square == OGRE or square == PIT:
                continue
            if percept.stench and percept.breeze:
                if square == UNKNOWN:
                    if self.ogreLocation == None:
                        self.setCell(x,y, OGREPITP)
                    else:
                        self.setCell(x,y, PITP)
            elif percept.stench and not percept.breeze:
                if square == UNKNOWN or square == OGREPITP:
                    if  self.ogreLocation == None:
                        self.setCell(x, y, OGREP)
                    else:
                        self.setCell(x, y, SAFE)
                elif square == PITP:
                    self.setCell(x, y, SAFE)
            elif not percept.stench and percept.breeze:
                if square == UNKNOWN  or square == OGREPITP:
                    self.setCell(x, y, PITP)
                elif square == OGREP:
                    self.setCell(x, y, SAFE)
            else:
                self.setCell(x, y, SAFE)

        # Gold
        if percept.glitter:
            self.setCell(self.posx, self.posy, GOLD)

        # Ogre killed
        if percept.scream:
            self.ogreIsKilled = True
            # Remove OGRE from all squares
            for (x, y) in self.getCellNeighbors(self.posx, self.posy):
                square = self.getCell(x, y)
                if square == OGREP or square == OGRE:
                    self.setCell(x, y, SAFE)
                elif square == OGREPITP:
                    self.setCell(x, y, PITP)

        # Confirm Ogre or Pit
        for y in range(self.size):
            for x in range(self.size):
                if self.getCell(x, y) == VISITED:
                    # Count the number OGREP in neighborhood
                    ogreCount = 0
                    for (px, py) in self.getCellNeighbors(x, y):
                        if self.getCell(px, py) in [OGREP, OGREPITP]:
                            ogreCount += 1
                    if ogreCount == 1: # Confirm OGREP as OGRE and discard other OGREP
                        for (px, py) in self.getCellNeighbors(x, y):
                            if self.getCell(px, py) in [OGREP, OGREPITP]:
                                self.setCell(px, py, OGRE)
                                self.ogreLocation = (px, py)
                                for y1 in range(self.size):
                                    for x1 in range(self.size):
                                        if self.getCell(x1, y1) == OGREP:
                                            self.setCell(x1, y1, SAFE)
                                        if self.getCell(x1, y1) == OGREPITP:
                                            self.setCell(x1, y1, PITP)
                                break;
                    # Count the number of PITP in neighborhood
                    pitCount = 0
                    for (px, py) in self.getCellNeighbors(x, y):
                        if self.getCell(px, py) in [PIT, PITP, OGREPITP]:
                            pitCount += 1
                    if pitCount == 1:
                        for (px, py) in self.getCellNeighbors(x, y):
                            if self.getCell(px, py) in [PIT, PITP, OGREPITP]:
                                self.setCell(px, py, PIT)
                                break;
        return self
    
    def updateStateFromAction( self, action ):
        self.action = action
        if self.action == GRAB:
            self.goldIsGrabbed = True
            self.setCell(self.posx, self.posy, VISITED)
        elif self.action == LEFT:
            self.direction = (self.direction + 3) % 4
        elif self.action == RIGHT:
            self.direction = (self.direction + 1) % 4
        elif self.action == FORWARD:
            if self.canGoForward():
                self.setCell(self.posx, self.posy, VISITED)
                self.posx, self.posy = self.getForwardPosition(self.posx, self.posy, self.direction)

    def getOgrePlace( self ):
        return self.ogreLocation

    def isShootingPositionFor( self, x, y ):
        if self.direction == 0 and self.posx == x and self.posy > y:
            return True
        if self.direction == 1 and self.posy == y and self.posx < x:
            return True
        if self.direction == 2 and self.posx == x and self.posy < y:
            return True
        if self.direction == 3 and self.posy == y and self.posx > x:
            return True
        return False
