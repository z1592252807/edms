from reportlab.pdfbase.pdfmetrics import stringWidth
def date_font_size(page_width,page_height,placement,text):
    w=placement['width']*page_width;h=placement['height']*page_height
    desired=max(6,min(h*.22,w*.08))
    return max(1,min(16,min(page_width,page_height)*.022,desired,w*.9/stringWidth(text,'Helvetica',1)))
