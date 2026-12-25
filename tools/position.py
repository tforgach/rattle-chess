"""Reads positions: what stands where, and what attacks what."""

KNIGHT = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]
STRAIGHT = [(0, 1), (1, 0), (0, -1), (-1, 0)]
DIAGONAL = [(1, 1), (1, -1), (-1, -1), (-1, 1)]


def read_board(fen):
    """The pieces by square, such as {"e1": "K"}."""
    board = {}
    for row, text in enumerate(fen.split()[0].split("/")):
        file = 0
        for char in text:
            if char.isdigit():
                file += int(char)
            else:
                board["abcdefgh"[file] + str(8 - row)] = char
                file += 1
    return board


def is_attacked(board, square, by_white):
    file, rank = ord(square[0]), int(square[1])

    def hits(steps, kinds, far):
        for right, up in steps:
            for distance in range(1, 8 if far else 2):
                piece = board.get(chr(file + right * distance) + str(rank + up * distance))
                if piece:
                    if piece.isupper() == by_white and piece.lower() in kinds:
                        return True
                    break
        return False

    ahead = -1 if by_white else 1
    return (
        hits(KNIGHT, "n", False)
        or hits(STRAIGHT, "rq", True)
        or hits(DIAGONAL, "bq", True)
        or hits(STRAIGHT + DIAGONAL, "k", False)
        or hits([(-1, ahead), (1, ahead)], "p", False)
    )


def king_attacked(board, white):
    king = next(at for at, piece in board.items() if piece == ("K" if white else "k"))
    return is_attacked(board, king, not white)


def in_check(fen):
    return king_attacked(read_board(fen), fen.split()[1] == "w")


def after(board, move):
    """The board after a move. It leaves out the rook in castling and a pawn taken en passant."""
    board = dict(board)
    piece = board.pop(move[:2])
    board[move[2:4]] = (move[4].upper() if piece.isupper() else move[4]) if move[4:] else piece
    return board
