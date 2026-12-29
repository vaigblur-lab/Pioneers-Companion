"""Respond to another player's call for quotes from the windowless seat."""
import re

RES = "brick grain ore wool lumber".split()


def amounts(values):
    return {r: int(n) for r, n in zip(RES, values) if int(n)}


def vector(cards):
    return " ".join(str(cards.get(r, 0)) for r in RES)


def parse_cards(phrase):
    words = phrase.split()
    if not words or len(words) % 2:
        raise ValueError("Use count and resource pairs, e.g. 1 wool for 2 ore.")
    result = {}
    for qty, name in zip(words[::2], words[1::2]):
        if name not in RES or name in result or not re.fullmatch(r"[1-9]|1[0-9]", qty):
            raise ValueError("Use each resource once per side with a count from 1 to 19.")
        result[name] = int(qty)
    return result


class Trade:
    """Only server events change the state of an incoming request."""
    def __init__(self):
        self.sequence = 0
        self.next_quote = 1
        self.close()

    def close(self):
        self.call = None
        self.response = None
        self.quotes = {}

    def opened(self, words):
        self.sequence += 1
        self.call = dict(id=self.sequence, offered=amounts(words[3:8]),
                         wanted=amounts(words[9:14]))
        # The server retains compatible quotes when Blue changes the filters.
        self.response = None

    def quote_event(self, words):
        action = words[1]
        if action == "finish":
            self.quotes.clear()
            self.response = "declined"
        elif action == "delete":
            self.quotes.pop(int(words[2]), None)
            if not self.quotes and self.response == "quoted":
                self.response = None
        elif action == "quote":
            number = int(words[2])
            self.next_quote = max(self.next_quote, number + 1)
            self.quotes[number] = dict(give=amounts(words[4:9]), get=amounts(words[10:15]))
            self.response = "quoted"

    def accepted(self, number):
        self.quotes.pop(number, None)
        self.response = "exchanged"

    def report(self):
        if self.call is None:
            return None
        return dict(self.call, response=self.response, quotes=self.quotes.copy())

    def prepare(self, command, hand):
        """Map a decision to a responder action. The caller alone accepts a quote."""
        if not self.call or self.response == "declined":
            raise ValueError("No open request to answer.")
        decision, sep, message = command.partition(" say ")
        if sep and not message.strip():
            raise ValueError("Missing chat explanation.")
        parts = decision.split(maxsplit=3)
        if len(parts) < 3 or parts[1] != str(self.sequence):
            raise ValueError("Check the current trade request ID.")
        action = parts[2]
        if action == "decline" and len(parts) == 3:
            return "domestic-quote finish", message
        if action == "accept" and len(parts) == 3:
            give, get = self.call["wanted"], self.call["offered"]
            if len(give) != 1 or len(get) != 1:
                raise ValueError("Multiple choices or empty filters. Specify a counteroffer.")
        elif action == "counter" and len(parts) == 4:
            left, _, right = parts[3].partition(" for ")
            give, get = parse_cards(left), parse_cards(right)
        else:
            raise ValueError("Use accept, counter 1 wool for 2 ore, or decline.")
        if not (give.keys() <= self.call["wanted"].keys() and
                get.keys() <= self.call["offered"].keys()) or give.keys() & get.keys():
            raise ValueError("Choose distinct resources within the caller's filters.")
        if any(qty > hand[RES.index(r)] for r, qty in give.items()):
            raise ValueError("Cannot supply that quote. Counter or decline instead.")
        if dict(give=give, get=get) in self.quotes.values():
            raise ValueError("That quote is already open.")
        return (f"domestic-quote quote {self.next_quote} supply {vector(give)} "
                f"receive {vector(get)}", message)
