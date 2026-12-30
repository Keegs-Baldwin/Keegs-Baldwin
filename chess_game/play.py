"""Playable chess in a GitHub README: visitors are White, a small bot is Black.

Usage: play.py "chess|move|e2e4" | "chess|new" | --render
Prints a message for the visitor. Exits 1 if the request was rejected.
"""
import json
import random
import re
import sys
from pathlib import Path
from urllib.parse import quote

import chess
import chess.svg

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "chess_game"
STATE = HERE / "state.json"
README = ROOT / "README.md"
REPO = "Keegs-Baldwin/Keegs-Baldwin"
START, END = "<!-- CHESS:START -->", "<!-- CHESS:END -->"
VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
MATE = 100_000
DEPTH = 3


def evaluate(board):
    """Material plus a small bonus for central pieces, for the side to move."""
    score = 0
    for square, piece in board.piece_map().items():
        file, rank = chess.square_file(square), chess.square_rank(square)
        value = VALUES[piece.piece_type]
        if piece.piece_type != chess.KING:
            value += 12 - 3 * int(abs(file - 3.5) + abs(rank - 3.5))
        score += value if piece.color == board.turn else -value
    return score


def ordered(board):
    return sorted(board.legal_moves,
                  key=lambda m: (board.is_capture(m), bool(m.promotion)), reverse=True)


def search(board, depth, alpha, beta):
    if board.is_checkmate():
        return -MATE - depth
    if board.is_stalemate() or board.is_insufficient_material():
        return 0
    if depth == 0:
        return evaluate(board)
    for move in ordered(board):
        board.push(move)
        score = -search(board, depth - 1, -beta, -alpha)
        board.pop()
        if score >= beta:
            return beta
        alpha = max(alpha, score)
    return alpha


def bot_move(board):
    moves = list(board.legal_moves)
    random.shuffle(moves)
    best, best_score = moves[0], -10 * MATE
    for move in moves:
        board.push(move)
        score = -search(board, DEPTH - 1, -10 * MATE, -best_score)
        board.pop()
        if score > best_score:
            best, best_score = move, score
    return best


def load():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"game": 1, "moves": [], "visitors": 0, "bot": 0, "draws": 0}


def replay(state):
    board = chess.Board()
    for uci in state["moves"]:
        board.push_uci(uci)
    return board


def link(label, command):
    body = "Just press the green button to submit. The board updates in about a minute."
    return (f"[{label}](https://github.com/{REPO}/issues/new"
            f"?title={quote(command, safe='')}&body={quote(body)})")


def render(state, board):
    for old in HERE.glob("board-*.svg"):
        old.unlink()
    # A new filename every move, so GitHub's image cache never shows an old board.
    name = f"board-{state['game']}-{len(state['moves'])}.svg"
    check = board.king(board.turn) if board.is_check() else None
    (HERE / name).write_text(chess.svg.board(
        board, size=400, lastmove=board.peek() if board.move_stack else None, check=check))

    lines = [START, f'<img src="chess_game/{name}" width="400" alt="Current chess board">', ""]
    if board.is_game_over(claim_draw=True):
        result = board.result(claim_draw=True)
        text = {"1-0": "Visitors won!", "0-1": "The bot won."}.get(result, "It's a draw.")
        lines += [f"**{text}** {link('Start a new game', 'chess|new')}", ""]
    else:
        lines += ["**You are White. Pick a move:**", "", "| Piece | Moves |", "| --- | --- |"]
        by_square = {}
        for move in board.legal_moves:
            by_square.setdefault(move.from_square, []).append(move)
        for square in sorted(by_square):
            piece = board.piece_at(square)
            moves = " · ".join(link(board.san(m).replace("#", "\\#"), f"chess|move|{m.uci()}")
                               for m in sorted(by_square[square], key=lambda m: m.uci()))
            name = chess.piece_name(piece.piece_type).capitalize()
            lines.append(f"| {piece.unicode_symbol()} {name} {chess.square_name(square)} | {moves} |")
        lines.append("")
    lines += [f"Score: visitors {state['visitors']}, bot {state['bot']}, draws {state['draws']}", END]

    text = README.read_text()
    before, rest = text.split(START, 1)
    README.write_text(before + "\n".join(lines) + rest.split(END, 1)[1])
    STATE.write_text(json.dumps(state, indent=2) + "\n")


def record_result(state, board):
    key = {"1-0": "visitors", "0-1": "bot"}.get(board.result(claim_draw=True), "draws")
    state[key] += 1


def main(command):
    state = load()
    board = replay(state)
    if command == "--render":
        render(state, board)
        return 0
    over = board.is_game_over(claim_draw=True)
    if command == "chess|new":
        if not over:
            print("This game is still going, so make a move instead.")
            return 1
        state["game"] += 1
        state["moves"] = []
        render(state, chess.Board())
        print("New game started. You are White.")
        return 0
    match = re.fullmatch(r"chess\|move\|([a-h][1-8][a-h][1-8][qrbn]?)", command)
    if not match:
        print("I couldn't read that move. Please use the links on the profile.")
        return 1
    move = chess.Move.from_uci(match[1])
    if over or move not in board.legal_moves:
        print("That move isn't possible any more. Someone may have played first, so refresh and try again.")
        return 1
    message = f"You played **{board.san(move)}**."
    board.push(move)
    state["moves"].append(move.uci())
    if not board.is_game_over(claim_draw=True):
        reply = bot_move(board)
        message += f" The bot replied **{board.san(reply)}**."
        board.push(reply)
        state["moves"].append(reply.uci())
    if board.is_game_over(claim_draw=True):
        record_result(state, board)
        message += f" Game over: {board.result(claim_draw=True)}."
    render(state, board)
    print(message + f" [See the board](https://github.com/{REPO.split('/')[0]})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
