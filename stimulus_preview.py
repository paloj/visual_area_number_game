"""Shared Wall Break text sizing and scale-preserving menu previews."""
from game_core import stimulus_sizes


def fitted_font(pg,settings,spacing):
    if not settings.get('fit_text_to_square',False):
        size=settings['font_size']
        return pg.font.Font(None,size),size
    low,high=settings['fit_font_min'],settings['fit_font_max']
    chosen=low
    while low<=high:
        middle=(low+high)//2
        font=pg.font.Font(None,middle)
        sizes=stimulus_sizes(font,settings)
        if max(max(w,h) for w,h in sizes)<=max(1,spacing-4):
            chosen=middle;low=middle+1
        else:high=middle-1
    return pg.font.Font(None,chosen),chosen


def draw_square_preview(display,rect,settings,spacing):
    from advanced_settings import rgb
    pg=display.pg
    if spacing<1:return
    font,size=fitted_font(pg,settings,spacing)
    sizes=stimulus_sizes(font,settings)
    widest=max(w for w,h in sizes);tallest=max(h for w,h in sizes)
    # Use a wide representative expression, including two-digit operands when enabled.
    texts=['8+1']
    if '-' in settings.get('operations','+'):texts.append('18-9')
    if '*' in settings.get('operations','+'):texts.append('9×1')
    if '/' in settings.get('operations','+'):texts.append('81÷9')
    text=max(texts,key=lambda t:font.size(t)[0])
    surface=font.render(text,True,rgb(settings['text_hex']))
    chart=pg.Rect(rect.x,rect.y,max(1,int(rect.width*.48)),rect.height)
    scale=min(chart.width/max(3*spacing,widest+8),chart.height/max(3*spacing,tallest+8))
    old_clip=display.screen.get_clip();display.screen.set_clip(rect)
    pg.draw.rect(display.screen,rgb(settings['background_hex']),rect)
    step=spacing*scale
    for y in range(-1,2):
        for x in range(-1,2):
            box=pg.Rect(round(chart.centerx+(x-.5)*step),round(chart.centery+(y-.5)*step),max(1,round(step)),max(1,round(step)))
            pg.draw.rect(display.screen,(35,61,76) if x==y==0 else (24,37,49),box)
            pg.draw.rect(display.screen,(95,150,166),box,1)
            if x==y==0:
                from wall_break import draw_cracks
                draw_cracks(pg,display.screen,box,4,rgb(settings['wall_crack_hex']),settings['wall_crack_opacity'])
    rendered=pg.transform.smoothscale(surface,(max(1,round(surface.get_width()*scale)),max(1,round(surface.get_height()*scale))))
    display.screen.blit(rendered,rendered.get_rect(center=chart.center))
    overlap=widest>spacing-4 or tallest>spacing-4
    lines=[f'Box {spacing}px / font {size}px',
           'Text overlaps neighbors' if overlap else 'Text fits inside the square',
           'Scaled preview']
    for i,line in enumerate(lines):
        label=display.small_font.render(line,True,(255,180,120) if overlap and i==1 else (180,199,215))
        display.screen.blit(label,(chart.right+4,rect.y+i*display.small_font.get_linesize()))
    display.screen.set_clip(old_clip)
