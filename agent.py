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
        self.kb = KnowledgeBase(gridSize)
        self.arrowAvailable = True
        self.pendingShot = None      
        
    def think( self, percept, action, score ):
        """
        Returns the best action regarding the current state of the game.
        Available actions are ['left', 'right', 'forward', 'shoot', 'grab', 'climb'].
        """
        cell = (self.state.posx,self.state.posy)
        self.state.score = score
        if self.pendingShot is not None:
            (x, y, d) = self.pendingShot
            self.kb.registerShot(x, y, d, percept.scream)
            self.pendingShot = None
        self.kb.observe(cell,percept)
        chosen = self.decide(percept)
        self.state.updateStateFromAction(chosen)
        return chosen

    def decide(self, percept):
        st = self.state
        kb = self.kb
        start = (st.posx, st.posy, st.direction)

        if percept.glitter and not st.goldIsGrabbed:
            return GRAB
        if kb.ogreAlive and self.arrowAvailable and kb.candidates:
            plan = self.planShot(start)
            if plan is not None and len(plan) <= 80:
                if len(plan) == 0:            
                    self.arrowAvailable = False
                    self.pendingShot = start
                    return SHOOT
                return plan[0]                

        if not st.goldIsGrabbed:
            targets = kb.safe - kb.visited
            if targets:
                plan = self.search(start, kb.safe,
                                lambda s: (s[0], s[1]) in targets,
                                lambda x, y: min(abs(x - tx) + abs(y - ty) for (tx, ty) in targets))
                if plan:
                    return plan[0]

        if (st.posx, st.posy) == (1, 1):
            return CLIMB
        plan = self.search(start, kb.safe,
                        lambda s: (s[0], s[1]) == (1, 1),
                        lambda x, y: abs(x - 1) + abs(y - 1))
        if plan:
            return plan[0]
        return CLIMB


    def result(self, state, action, allowed):
        (x, y, d) = state
        if action == LEFT:
            return (x, y, (d + 3) % 4)
        if action == RIGHT:
            return (x, y, (d + 1) % 4)
        (nx, ny) = self.state.getForwardPosition(x, y, d)
        if (nx, ny) in allowed:
            return (nx, ny, d)
        return None   
    def search(self, start, allowed, isGoal, heuristic):
        frontier = utils.PriorityQueue()
        frontier.push((start, []), heuristic(start[0], start[1]))
        best = {start: 0}
        while not frontier.isEmpty():
            ((state, path), _) = frontier.pop()
            if isGoal(state):
                return path
            for action in (FORWARD, LEFT, RIGHT):
                nxt = self.result(state, action, allowed)
                if nxt is None:
                    continue
                g = len(path) + 1
                if nxt in best and best[nxt] <= g:
                    continue
                best[nxt] = g
                frontier.push((nxt, path + [action]), g + heuristic(nxt[0], nxt[1]))
        return None
    def shotStates(self):
        kb = self.kb
        states = set()
        for (x, y) in kb.safe:
            for d in range(4):
                covered = set()
                (cx, cy) = (x, y)
                while True:
                    (cx, cy) = self.state.getForwardPosition(cx, cy, d)
                    if not (1 <= cx <= kb.size - 2 and 1 <= cy <= kb.size - 2):
                        break
                    if (cx, cy) in kb.candidates:
                        covered.add((cx, cy))
                if covered == kb.candidates:
                    states.add((x, y, d))
        return states

    def planShot(self, start):
        goals = self.shotStates()
        if not goals:
            return None
        return self.search(start, self.kb.safe,
                        lambda s: s in goals,
                        lambda x, y: 0)
class KnowledgeBase():
    def __init__(self, gridSize):
        self.size = gridSize
        self.visited = set()
        self.breeze = {}
        self.stench = {}
        self.safe = set()
        self.candidates = set() 
        self.ogreAlive = True
        self.excluded = set()   

    def observe(self, cell, percept):
        self.visited.add(cell)
        self.breeze[cell] = percept.breeze
        self.stench[cell] = percept.stench
        self.updOgre()
        self.updSafe()

    def neighbor(self, cell):
        (x, y) = cell
        res = []
        for (dx, dy) in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            c = (x + dx, y + dy)
            if 1 <= c[0] <= self.size - 2 and 1 <= c[1] <= self.size - 2:
                res.append(c)
        return res

    def updSafe(self):
        self.safe = set(self.visited)
        for v in self.visited:
            if not self.breeze[v]:
                for c in self.neighbor(v):
                    if c not in self.candidates:
                        self.safe.add(c)
        
    def updOgre(self):
        if not self.ogreAlive:
            self.candidates = set()
            return
        self.candidates = set()
        for x in range(1, self.size - 1):
            for y in range(1, self.size - 1):
                c = (x, y)
                if c in self.visited or c in self.excluded or c == (1, 1):
                    continue
                ok = True
                for v in self.visited:
                    near = abs(c[0] - v[0]) + abs(c[1] - v[1]) == 1
                    if self.stench[v] != near:
                        ok = False
                        break
                if ok:
                    self.candidates.add(c)

    def registerShot(self, x, y, d, scream):
        if scream:
            self.ogreAlive = False
        else:
            (cx, cy) = (x, y)
            while True:
                cx += DIRECTION_TABLE[d][0]
                cy += DIRECTION_TABLE[d][1]
                if not (1 <= cx <= self.size - 2 and 1 <= cy <= self.size - 2):
                    break
                self.excluded.add((cx, cy))
        self.updOgre()
        self.updSafe()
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
