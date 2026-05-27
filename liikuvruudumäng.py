import pygame
import random
import sys
import math
import struct
import io

pygame.init()
try:
    pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
    MIXER_OK = True
except pygame.error:
    MIXER_OK = False

W, H = 800, 500
PLAYER_SIZE = 20
FPS = 60

WHITE  = (255, 255, 255)
BLACK  = (0,   0,   0)
BLUE   = (74,  144, 217)
RED    = (226, 75,  74)
GREEN  = (80,  200, 100)
YELLOW = (250, 200, 50)
ORANGE = (240, 130, 30)
GRAY   = (30,  30,  30)
DGRAY  = (50,  50,  50)
LGRAY  = (180, 180, 180)
MGRAY  = (100, 100, 100)
PURPLE = (150, 80,  220)

# --- Heli genereerimine (numpy-vaba, WAV mälupuhver) ---
def make_sound(freq, duration_ms, volume=0.3, wave='sine'):
    sample_rate = 44100
    n = int(sample_rate * duration_ms / 1000)
    samples = []
    for i in range(n):
        t = i / sample_rate
        if wave == 'sine':
            v = math.sin(2 * math.pi * freq * t)
        elif wave == 'square':
            v = 1.0 if math.sin(2 * math.pi * freq * t) > 0 else -1.0
        else:
            v = random.uniform(-1, 1)
        fade = min(1.0, (n - i) / max(1, sample_rate * 0.05))
        samples.append(int(v * volume * fade * 32767))
    data = struct.pack(f'<{n}h', *samples)
    buf = io.BytesIO()
    buf.write(b'RIFF')
    buf.write(struct.pack('<I', 36 + len(data)))
    buf.write(b'WAVEfmt ')
    buf.write(struct.pack('<IHHIIHH', 16, 1, 1, sample_rate, sample_rate * 2, 2, 16))
    buf.write(b'data')
    buf.write(struct.pack('<I', len(data)))
    buf.write(data)
    buf.seek(0)
    return pygame.mixer.Sound(buf)

SOUND_OK = False
snd_collect = snd_die = snd_level = snd_extra = None
if MIXER_OK:
    try:
        snd_collect = make_sound(880,  120, 0.25, 'sine')
        snd_die     = make_sound(150,  400, 0.3,  'square')
        snd_level   = make_sound(660,  300, 0.25, 'sine')
        snd_extra   = make_sound(1100, 200, 0.2,  'sine')
        SOUND_OK = True
    except Exception:
        pass

def play_sound(snd):
    if SOUND_OK and snd:
        try: snd.play()
        except: pass

screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Liikuv Ruut")
clock = pygame.time.Clock()

font_big   = pygame.font.SysFont(None, 60)
font_mid   = pygame.font.SysFont(None, 36)
font_small = pygame.font.SysFont(None, 24)
font_tiny  = pygame.font.SysFont(None, 20)

# ---- Abifunktsioonid ----

def draw_text_center(surf, text, font, color, cx, cy):
    s = font.render(text, True, color)
    surf.blit(s, s.get_rect(center=(cx, cy)))

def draw_button(surf, text, font, rect, hover=False):
    col = (80, 80, 80) if hover else (50, 50, 50)
    pygame.draw.rect(surf, col, rect, border_radius=6)
    pygame.draw.rect(surf, LGRAY, rect, 1, border_radius=6)
    s = font.render(text, True, WHITE)
    surf.blit(s, s.get_rect(center=rect.center))

def draw_rounded(surf, color, rect, radius=4, border=0, border_color=None):
    pygame.draw.rect(surf, color, rect, border_radius=radius)
    if border and border_color:
        pygame.draw.rect(surf, border_color, rect, border, border_radius=radius)

# ---- Takistus ----

class Obstacle:
    def __init__(self, x, y, w, h, moving=False, speed=0, axis='x'):
        self.rect  = pygame.Rect(x, y, w, h)
        self.ox, self.oy = x, y
        self.moving = moving
        self.speed  = speed
        self.axis   = axis
        self.t      = random.uniform(0, math.pi * 2)
        self.range  = random.randint(40, 120)

    def update(self, dt):
        if not self.moving: return
        self.t += self.speed * dt
        offset = math.sin(self.t) * self.range
        if self.axis == 'x':
            self.rect.x = int(self.ox + offset)
        else:
            self.rect.y = int(self.oy + offset)
        self.rect.clamp_ip(pygame.Rect(0, 0, W, H))

    def draw(self, surf):
        col    = (40, 20, 60) if self.moving else (20, 20, 20)
        border = (60, 30, 90) if self.moving else DGRAY
        draw_rounded(surf, col, self.rect, 3, 1, border)

# ---- Toiduosake ----

class Food:
    def __init__(self):
        self.anim = random.uniform(0, math.pi * 2)
        self.respawn()

    def respawn(self):
        self.rect  = pygame.Rect(random.randint(10, W - 20), random.randint(10, H - 50), 14, 14)
        self.value = random.choice([1, 1, 1, 2, 3])
        self.color = {1: GREEN, 2: YELLOW, 3: ORANGE}[self.value]

    def update(self, dt):
        self.anim += 3 * dt

    def draw(self, surf):
        bob = int(math.sin(self.anim) * 2)
        r = pygame.Rect(self.rect.x, self.rect.y + bob, self.rect.w, self.rect.h)
        pygame.draw.ellipse(surf, self.color, r)
        pygame.draw.ellipse(surf, WHITE, r, 1)
        if self.value > 1:
            v = font_tiny.render(str(self.value), True, WHITE)
            surf.blit(v, v.get_rect(center=r.center))

# ---- Takistuste genereerimine ----

def generate_obstacles(count, moving_frac=0.0):
    obs = []
    safe = pygame.Rect(10, 10, 100, 100)
    attempts = 0
    while len(obs) < count and attempts < 800:
        attempts += 1
        w = random.randint(28, 85)
        h = random.randint(18, 55)
        x = random.randint(0, W - w)
        y = random.randint(0, H - h - 30)
        r = pygame.Rect(x, y, w, h)
        if r.colliderect(safe.inflate(20, 20)): continue
        if any(r.inflate(8, 8).colliderect(o.rect) for o in obs): continue
        moving = random.random() < moving_frac
        speed  = random.uniform(1.5, 3.5) if moving else 0
        axis   = random.choice(['x', 'y'])
        obs.append(Obstacle(x, y, w, h, moving, speed, axis))
    return obs

# ---- Efektid ----

class Particle:
    def __init__(self, x, y, color):
        self.x, self.y = float(x), float(y)
        self.vx = random.uniform(-3, 3)
        self.vy = random.uniform(-4, 0.5)
        self.life = 1.0
        self.color = color
        self.size = random.randint(3, 7)

    def update(self, dt):
        self.x  += self.vx
        self.y  += self.vy
        self.vy += 5 * dt
        self.life -= dt * 2.5

    def draw(self, surf):
        if self.life <= 0: return
        alpha = max(0, int(self.life * 255))
        s = pygame.Surface((self.size * 2, self.size * 2), pygame.SRCALPHA)
        pygame.draw.circle(s, (*self.color, alpha), (self.size, self.size), self.size)
        surf.blit(s, (int(self.x) - self.size, int(self.y) - self.size))

def spawn_particles(particles, x, y, color, n=12):
    for _ in range(n):
        particles.append(Particle(x, y, color))

# ---- Ekraanid ----

def start_screen():
    btn = pygame.Rect(W // 2 - 110, H // 2 + 60, 220, 46)
    t = 0.0
    while True:
        dt = clock.tick(FPS) / 1000
        t += dt
        mx, my = pygame.mouse.get_pos()
        hover = btn.collidepoint(mx, my)
        for event in pygame.event.get():
            if event.type == pygame.QUIT: pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN: return
            if event.type == pygame.MOUSEBUTTONDOWN and hover: return

        screen.fill(GRAY)
        for i in range(5):
            r = int(30 + 10 * math.sin(t + i))
            pygame.draw.circle(screen, DGRAY,
                (int(W * 0.1 + i * W * 0.2), int(H * 0.5 + 60 * math.sin(t * 0.7 + i))), r)

        draw_text_center(screen, "Liikuv Ruut", font_big, WHITE, W // 2, H // 2 - 70)
        lines = [
            "Nooleklahvid - liigu",
            "Kogu punkte (rohelised / kollased / oranZid ringid)",
            "Valti musti takistusi - sul on 3 elu",
            "Raskus kasvab iga tasemega",
        ]
        for i, line in enumerate(lines):
            draw_text_center(screen, line, font_tiny, LGRAY, W // 2, H // 2 - 10 + i * 22)
        draw_button(screen, "Alusta mangu  [Enter]", font_mid, btn, hover)
        pygame.display.flip()

def game_over_screen(score, level, hi):
    btn = pygame.Rect(W // 2 - 120, H // 2 + 60, 240, 46)
    while True:
        mx, my = pygame.mouse.get_pos()
        hover = btn.collidepoint(mx, my)
        for event in pygame.event.get():
            if event.type == pygame.QUIT: pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_r: return
            if event.type == pygame.MOUSEBUTTONDOWN and hover: return

        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 170))
        screen.blit(overlay, (0, 0))
        draw_text_center(screen, "Mang labi!", font_big, RED, W // 2, H // 2 - 80)
        draw_text_center(screen, f"Skoor: {score}   Tase: {level}", font_mid, WHITE, W // 2, H // 2 - 20)
        if score >= hi:
            draw_text_center(screen, "Uus rekord!", font_mid, YELLOW, W // 2, H // 2 + 20)
        else:
            draw_text_center(screen, f"Rekord: {hi}", font_small, LGRAY, W // 2, H // 2 + 20)
        draw_button(screen, "Proovi uuesti  [R]", font_mid, btn, hover)
        pygame.display.flip()
        clock.tick(FPS)

# ---- Põhimäng ----

def play(hi_score):
    LIVES_START = 3
    FOOD_COUNT  = 5

    player     = pygame.Rect(30, 30, PLAYER_SIZE, PLAYER_SIZE)
    lives      = LIVES_START
    score      = 0
    level      = 1
    elapsed    = 0.0
    invincible = 0.0
    particles  = []
    flash_msg  = []  # [tekst, x, y, eluiga, color]

    def get_speed():       return 3 + level * 0.4
    def get_obs_count():   return min(8 + level * 2, 22)
    def get_moving_frac(): return min(0.1 + level * 0.08, 0.6)

    obstacles = generate_obstacles(get_obs_count(), get_moving_frac())
    foods     = [Food() for _ in range(FOOD_COUNT)]

    def next_level():
        nonlocal level, obstacles, foods
        level += 1
        play_sound(snd_level)
        obstacles = generate_obstacles(get_obs_count(), get_moving_frac())
        foods     = [Food() for _ in range(FOOD_COUNT)]
        flash_msg.append(["Tase " + str(level) + "!", W // 2, H // 2, 1.5, YELLOW])

    def lose_life():
        nonlocal lives, invincible
        lives -= 1
        play_sound(snd_die)
        spawn_particles(particles, player.centerx, player.centery, (226, 75, 74), 16)
        if lives <= 0:
            return False
        invincible = 2.0
        flash_msg.append([str(lives) + " elu jaanud", W // 2, H // 2, 1.2, RED])
        return True

    while True:
        dt = clock.tick(FPS) / 1000
        elapsed   += dt
        invincible = max(0, invincible - dt)

        for event in pygame.event.get():
            if event.type == pygame.QUIT: pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                pygame.quit(); sys.exit()

        speed = get_speed()
        keys  = pygame.key.get_pressed()
        dx = (keys[pygame.K_RIGHT] - keys[pygame.K_LEFT]) * speed
        dy = (keys[pygame.K_DOWN]  - keys[pygame.K_UP])   * speed
        player.x = max(0, min(W - PLAYER_SIZE, player.x + int(dx)))
        player.y = max(0, min(H - PLAYER_SIZE - 30, player.y + int(dy)))

        for obs in obstacles:
            obs.update(dt)

        for food in foods:
            food.update(dt)
            if player.colliderect(food.rect):
                score += food.value
                play_sound(snd_collect)
                spawn_particles(particles, food.rect.centerx, food.rect.centery, food.color, 8)
                flash_msg.append(["+" + str(food.value), food.rect.centerx, food.rect.centery - 10, 0.8, food.color])
                food.respawn()
                if score > 0 and score % 15 == 0:
                    next_level()

        if invincible <= 0:
            for obs in obstacles:
                if player.colliderect(obs.rect):
                    alive = lose_life()
                    if not alive:
                        screen.fill(GRAY)
                        for o in obstacles: o.draw(screen)
                        for f in foods: f.draw(screen)
                        pygame.draw.rect(screen, RED, player, border_radius=4)
                        pygame.display.flip()
                        pygame.time.wait(600)
                        return score, level
                    break

        particles = [p for p in particles if p.life > 0]
        for p in particles: p.update(dt)
        flash_msg = [m for m in flash_msg if m[3] > 0]
        for m in flash_msg: m[3] -= dt

        # --- Joonistamine ---
        screen.fill(GRAY)

        for obs in obstacles: obs.draw(screen)
        for food in foods: food.draw(screen)
        for p in particles: p.draw(screen)

        show_player = invincible <= 0 or int(invincible * 8) % 2 == 0
        if show_player:
            pcol = PURPLE if invincible > 0 else BLUE
            draw_rounded(screen, pcol, player, 4, 1, WHITE)

        for m in flash_msg:
            alpha = max(0, min(255, int(m[3] * 255)))
            s = font_mid.render(m[0], True, (*m[4], alpha))
            screen.blit(s, s.get_rect(center=(m[1], m[2])))

        # HUD
        pygame.draw.rect(screen, (20, 20, 20), pygame.Rect(0, H - 30, W, 30))
        pygame.draw.line(screen, DGRAY, (0, H - 30), (W, H - 30))

        for i in range(LIVES_START):
            col = RED if i < lives else DGRAY
            pygame.draw.rect(screen, col, pygame.Rect(10 + i * 22, H - 22, 14, 14), border_radius=3)

        sc_txt = font_small.render(f"Skoor: {score}  |  Rekord: {hi_score}", True, LGRAY)
        screen.blit(sc_txt, sc_txt.get_rect(midleft=(90, H - 15)))

        lv_txt = font_small.render(f"Tase {level}", True, YELLOW)
        screen.blit(lv_txt, lv_txt.get_rect(center=(W // 2, H - 15)))

        t_txt = font_small.render(f"Aeg: {int(elapsed)}s", True, MGRAY)
        screen.blit(t_txt, t_txt.get_rect(midright=(W - 10, H - 15)))

        pygame.display.flip()

# ---- Peatsükkel ----

def main():
    hi_score = 0
    while True:
        start_screen()
        score, level = play(hi_score)
        if score > hi_score:
            hi_score = score
        game_over_screen(score, level, hi_score)

main()