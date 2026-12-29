#!/usr/bin/env python3
"""Draw Pensta from the supplied reference poses with hand-shaped SVG paths.

Run: python3 frontend/pensta/draw.py
The web renderer instances the named parts and animates them around their joints.
Pass --devices to also export the Pi and widget frame atlas (requires ImageMagick).
No source images or third-party Python packages are needed.
"""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
from subprocess import run
from xml.etree import ElementTree as ET

INK = '#241611'
WHITE = '#fffdf9'
RED = '#e52b27'
GOLD = '#f1c553'


def path(group, d, fill=INK, **attrs):
    ET.SubElement(group, 'path', {'d': d, 'fill': fill, **attrs})


def ellipse(group, cx, cy, rx, ry, fill):
    ET.SubElement(group, 'ellipse', dict(cx=str(cx), cy=str(cy), rx=str(rx), ry=str(ry), fill=fill))


def group(svg, name):
    return ET.SubElement(svg, 'g', id=name)


def face(g, left, right, beak, scale=1):
    for x, y in (left, right):
        ellipse(g, x, y, 1.11 * scale, 1.08 * scale, WHITE)
        ellipse(g, x, y, .60 * scale, .62 * scale, INK)
    x, y = beak
    m = ET.SubElement(g, 'g', transform=f'translate({x},{y}) scale({scale})')
    ellipse(m, 0, 0, 1.66, 1.30, WHITE)
    path(m, 'M-1.05 0 Q-.13 .46 .95 -.18', 'none', stroke=INK,
         **{'stroke-width': '.31', 'stroke-linecap': 'round'})


def draw(svg):
    # Leaning, waving Pensta. Parts use a 40×44 coordinate grid with the floor at 44.
    foot = group(svg, 'near-foot')
    path(foot, 'M21 38.1 C19.4 39.2 18.2 39.1 17.1 37.8 C15.9 36.2 14.7 36 14.5 37.6 C14.5 39 16.2 39.7 16.5 40.1 C16.3 41.7 17.7 42.2 18.5 40.8 L21.7 39.4Z')
    foot = group(svg, 'far-foot')
    path(foot, 'M28.1 36.3 L27.2 40.8 C28.3 41.3 27.6 42.2 26.4 41.9 C24.7 43.8 23.4 42.7 24.4 41.8 L25.9 40.6 L22.4 38.9 L23.2 38 L26.4 39.5 L27.4 36.2Z')
    body = group(svg, 'leaning')
    path(body, 'M10.5 11.9 C7.4 10.1 7.5 6.9 9.1 4.3 C10.8 1.5 14.5 .7 17.2 1.5 C20.1 2.3 21.4 5.5 21 8.5 C22.7 10.2 24 12.3 25.9 14.3 C29 17 29.8 18.8 30.4 21.9 C31 25.6 31.8 28.1 32.6 31.7 C33 32.9 36.7 33.1 36.4 34.8 C36.2 36.2 32.6 36.7 29.9 36.5 C26.7 37.1 24.2 39.3 20.8 39.5 C18.4 39.6 17.7 38.9 18.5 37.1 C17.7 33.2 14.7 30.5 12.4 27.4 C10.3 24.5 9.3 20.9 9.7 17 C9.8 15.1 10.1 13.6 10.5 11.9Z')
    path(body, 'M11 11.9 Q13.2 12.4 16.5 11.8 C18.7 13.9 19.5 18.5 21.4 22 C23.9 26.5 28.9 29.7 28.8 35.7 C26 37.1 23.5 39.2 20.6 39 C19.1 38.9 18.8 38.6 19.1 37.1 C18.5 33.8 15.3 30.4 13 27.1 C10.8 24.1 10.1 20.7 10.2 17 C10.3 14.9 10.6 13.3 11 11.9Z', WHITE)
    path(body, 'M23.2 15 C27 16.1 31.1 19.2 33.5 22.1 C34.4 23.1 36.5 26 35.4 26.3 C34.8 26.6 32.1 23.5 29 22.1 C25.9 20.7 24.7 18.1 23.2 15Z')
    path(body, 'M26 17 C28.5 17.7 32.5 20.5 34.4 24.2 C32.5 22.2 30.8 21.5 29.3 20.8 C27.7 20 26.1 18.4 26 17Z', WHITE)
    face(body, (10.7, 6.8), (17.1, 5.9), (14.1, 8.1))
    # The flipper's shoulder is the local origin, so rotation doesn't tear the joint.
    wing = group(svg, 'wave-flipper')
    path(wing, 'M.55 -1.85 C-1.7 -.7 -2.7 -1.9 -4.8 -3.4 C-6.2 -4.6 -8.6 -5.4 -8.5 -4 C-8.2 -2.3 -5.4 .6 -3.5 1.7 C-2.2 2.5 -.5 2.2 .65 1.65Z')

    body = group(svg, 'conductor')
    path(body, 'M15 37 Q15.2 40.4 13.1 41.4 Q12.4 42.6 14.2 42.5 L15.4 41.9 Q15.6 43.3 16.4 43.2 L17.3 41.7 L18.5 42.7 Q19.6 42.8 19.3 41.5 L18.8 38Z M22 38 Q21.7 40.1 22.6 41.6 Q22 42.8 23.1 42.9 L24.1 41.9 L25.2 43.1 Q26.2 43.4 26.1 42 L27.5 42.3 Q28.5 41.8 27.4 41.2 Q25.8 40.9 26 37.6Z')
    path(body, 'M15.7 13.3 C14 5.5 27.9 5.2 27.6 13.4 C27.5 17.5 28.6 19.7 29.5 22.6 C31.7 27 31 34.5 29.2 37.4 Q27.5 40.8 20.4 40.8 C14.2 40.8 11.7 38.5 11.6 33.2 C11.3 26.5 12.6 22 14.4 18.8 Q15.3 16.3 15.7 13.3Z')
    path(body, 'M15.7 21.4 C17.3 18.8 23.4 19.8 25.2 21.5 C27.8 24.9 28.5 32.7 26.8 37.3 C25.2 41.6 15.4 41.4 13.8 37 C12.3 33.3 13.6 25.4 15.7 21.4Z', WHITE)
    path(body, 'M27.6 19.7 C31.1 21.4 33.8 28.1 33.4 32.4 C33.2 34.1 32.1 33.9 31.6 32.4 C31.1 29.8 29.2 26.9 27.2 25Z')
    face(body, (17.9, 14.3), (24.1, 14.7), (20.7, 16.9), .97)
    path(body, 'M14.5 9.8 C12 8.6 13.8 6.8 16.8 6 C20.7 4.8 26.3 5.7 28.7 7.7 C29.7 8.6 29 9.7 27.8 10.4 L27.3 12.4 Q21.2 10 15.2 11.6Z')
    path(body, 'M14.9 9.3 Q20.8 8.3 27.9 10 L27.6 11 Q21.5 9.1 15.1 10.4Z', RED)
    path(body, 'M14.7 10.2 Q20.9 9.1 27.7 10.9 L27.5 11.6 Q20.3 10.3 15.1 11Z', GOLD)
    ellipse(body, 20.9, 9, 1.15, .78, GOLD)
    path(body, 'M14.8 11 Q21 10 27.6 11.7 Q27.9 13.1 26.5 13.1 Q21.4 11.3 15.4 12.3 Q14.3 12 14.8 11Z')

    arm = group(svg, 'conductor-arm')
    path(arm, 'M.9 -.7 C-.5 -1.8 -2.8 -.7 -4.4 .7 C-6 1.9 -5.7 3.4 -4.2 3.5 C-2.3 3.4 -.5 2.3 .9 1.5Z')
    watch = group(svg, 'watch')
    path(watch, 'M-.7 -3 h1.4 v1 H-.7Z', '#8a7f71')
    ellipse(watch, 0, 0, 2.27, 2.27, INK)
    ellipse(watch, 0, 0, 1.79, 1.79, WHITE)
    path(watch, 'M0 -1.13 V0 L.89 .45', 'none', stroke=INK,
         **{'stroke-width': '.3', 'stroke-linecap': 'round'})
    flag = group(svg, 'flag')
    path(flag, 'M-.55 -10.8 H.55 V2.4 Q0 3.15 -.55 2.4Z', '#6f4b24')
    path(flag, 'M0 -11.1 Q-4.25 -12 -7.8 -10.9 L-8.45 -4.75 Q-4.3 -4.2 0 -5.1Z', RED,
         stroke=INK, **{'stroke-width': '.5', 'stroke-linejoin': 'round'})


def device_atlas(parts, output):
    # Columns: wave/conductor/waddle, each next/arriving/stopped. Row 0 is
    # the representative still; rows 1 and 2 are the motion's other poses.
    cell, px = 48, 144
    svg = ET.Element('svg', xmlns='http://www.w3.org/2000/svg', width=str(9 * px),
                     height=str(3 * px), viewBox=f'0 0 {9 * cell} {3 * cell}')

    def layer(parent, transform):
        return ET.SubElement(parent, 'g', transform=transform)

    def part(parent, name):
        parent.extend(deepcopy(parts[name][:]))

    for row in range(3):
        for col in range(9):
            routine, phase = divmod(col, 3)
            x, y = col * cell + 24, row * cell + 46
            pose = layer(svg, f'translate({x},{y})')
            if routine == 0 and phase == 1:
                pose = layer(pose, 'rotate(-5)')
            if routine == 2:
                transform = (
                    ('translate(-1,0) rotate(-6)', 'translate(0,0)', 'translate(-3,0) rotate(6)'),
                    ('translate(-4,0)',) * 3,
                    ('translate(-4,0) scale(1,.92) rotate(-8)', 'translate(-4,0)', 'translate(-4,0)'),
                )[phase][row]
                pose = layer(pose, transform)
            body = layer(pose, 'translate(-19,-44)')
            if routine == 1:
                part(body, 'conductor')
                angle = ((26, 0, 14), (0, -54, -25), (0, 13, 26))[phase][row]
                arm = layer(body, f'translate(13,22) rotate({angle})')
                placement = ('translate(-6,1.5)', 'translate(-4,1)', 'translate(-4,2) rotate(150)')[phase]
                part(layer(arm, placement), 'watch' if phase == 0 else 'flag')
                part(arm, 'conductor-arm')
            else:
                for foot in ('far-foot', 'near-foot'):
                    lift = routine == 2 and phase == 0 and row == (2 if foot == 'far-foot' else 0)
                    part(layer(body, 'translate(0,-1.8)') if lift else body, foot)
                angle = (24, 0, 12)[row] if routine == 0 and phase == 2 else 0
                part(layer(body, f'translate(10.2,18) rotate({angle})'), 'wave-flipper')
                part(body, 'leaning')
    run(['magick', '-background', 'none', 'svg:-', '-strip', f'PNG32:{output}'],
        input=ET.tostring(svg, encoding='utf-8'), check=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--devices', action='store_true', help='also render the device frame atlas')
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    svg = ET.Element('svg', xmlns='http://www.w3.org/2000/svg', viewBox='0 0 40 44')
    svg.append(ET.Comment(' Hand-drawn Pensta parts; generated by draw.py. '))
    defs = ET.SubElement(svg, 'defs')
    draw(defs)
    ET.indent(svg, space='  ')
    folder.joinpath('art.svg').write_text(ET.tostring(svg, encoding='unicode') + '\n', encoding='utf-8')
    if args.devices:
        atlas = folder.joinpath('frames.png')
        device_atlas({g.attrib['id']: g for g in defs}, atlas)
        drawable = folder.parents[1] / 'android/app/src/main/res/drawable-nodpi/pensta_frames.png'
        drawable.parent.mkdir(parents=True, exist_ok=True)
        drawable.write_bytes(atlas.read_bytes())


if __name__ == '__main__':
    main()
