"""The example picture of the template (made-up data). Two series differ in colour and in line style, and are named on the line."""
from common import ACCENT, CONTRAST, figure, num, save

x = list(range(0, 101, 5))
fig, ax = figure(74, 52)
ax.plot(x, [num("demo.new") * (1 - 2.718 ** (-t / 18)) for t in x], color=ACCENT)
ax.plot(x, [num("demo.old") * (1 - 2.718 ** (-t / 25)) for t in x], color=CONTRAST, ls="--")
ax.text(60, 90, "now", color=ACCENT, fontweight="bold"), ax.text(60, 45, "before", color=CONTRAST, fontweight="bold")
ax.set(xlabel="Trial", ylabel="Correct (%)", xlim=(0, 100), ylim=(0, 100), xticks=[0, 50, 100], yticks=[0, 50, 100])
save(fig, "example")
