# Boxes: does a player's last three games match what players looked like just before good managers bought them?
import pandas as pd, numpy as np
BOX = [('Form', '4.5+ points a game'), ('Returns', 'a goal or assist (clean sheet for keepers and defenders)'), ('Chances', 'expected goals and assists 0.5+ (bonus points for keepers and defenders)'),
       ('Starts', 'started all three'), ('Steady', 'no more than one game of 2 points or fewer'), ('Demand', 'more managers bought than sold him last week')]
def tick(A):
    back = A.pos.isin(['GKP', 'DEF'])
    T = pd.DataFrame({'Form': A.pts_3 >= 4.5, 'Returns': np.where(back, (A.cs_3 >= 1) | (A.returns_3 >= 1), A.returns_3 >= 1), 'Chances': np.where(back, A.bonus_3 >= 1, A.xgi_3 >= 0.5),
                      'Starts': A.starts_3 >= 3, 'Steady': A.blanks_3 <= 1, 'Demand': A.crowd_net_prev > 0}, index=A.index).astype(int)
    return T
