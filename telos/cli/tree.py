from ..telos import Telos
from ..board import dependencies_tree
from .common import print_dependency_tree


def cmd_tree(args):
    telos = Telos()
    b = telos.board
    boards = [b.done, b.manual, b.review, b.inprogress, b.ready, b.backlog, b.propose, b.ideas]
    tasks = {task.name: task for board in boards for task in board.tasks()}
    print_dependency_tree(dependencies_tree(*boards), tasks, telos.projects.several_rw)
    return 0


def add_parser(sub):
    parser = sub.add_parser("tree", help="view the tree structure of the boards")
    parser.set_defaults(func=cmd_tree)
