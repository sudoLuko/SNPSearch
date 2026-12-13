# Comments for HTML/CSS files


This file is the reference for all HTML/CSS files included in this project.


## Overview

This project uses a couple imported libraries to implement its user interface.

**Flask** is used to serve our website's pages. It runs the web server, matches addresses to functions, and handles requests and responses. `app.py` defines the routes for our website with Flask, one function for each address. It also holds the Flask application.

**Jinja** is our templating engine. It lets us define HTML files with statements that can be filled in later with Python. Jinja is used in each of our seven HTML files. `app.py` passes values into the templates at render time. Jinja also allows us to use conditionals in our HTML files, which is helpful when we have some parts of pages that should appear only under specific conditions.

**Simple.css** is a classless stylesheet that styles plain HTML elements. We use it to provide a base level of style across the project. It is loaded from a CDN in `base.html`. We extend the style of our project with `src/static/style.css`.

**Bootstrap Icons** are a free open-source set of around 2,000 small icons. The icons are SVG files and provided free, with attribution. We use their icons for the light/dark mode icons.

### advanced.html
The advanced search page of our search engine, and an extension of `base.html`. 

The structure of the form was adapted from the Simple.css demo. The attribution is linked in the source.

The form has options for five fields: keywords (similar to normal searching), page type, source, HPA section, and specific identifiers or genes. The user is able to fill in any combination of them, and when a user leaves one blank then that field is not considered for the query. Similar to `_search_form.html`, the form sends its values to `/search` and the current theme in a hidden field.

The name of each field directly matches the name that `app.py` reads. The layout is defined in `style.css`, where `.advanced-view` centers the box and sets the width, `.advanced-view input` and `.advanced-view select` stretch the fields to the width of the form.


### base.html
The skeleton that most of our other HTML files extend. It includes the boilerplate for HTML files, including the doctype and head sections. Simple.css and `style.css` are loaded here as well.

The theme is implemented in body tags. `app.py` passes a value called **theme** which is either light or dark, which `base.html` puts into the class in body. The themes are defined in `style.css`.

All of our other HTML pages then fill into the Jinja content block.

### index.html
The home page of our search engine and an extension of `base.html`.

It includes the `_search_form.html` that is also used in `results.html` and links towards the advanced search page. 

### results.html
The main results display after searching and an extension of `base.html`.

`_search_form.html` is included at the top so the user can continue searching from the results page. We use a conditional statement to include `_knowledge_panel.html` when the user's search returns a panel along with the results list.

The main results are displayed as result cards, a loop creates one card per result. These cards hold a title and a summary. The title is a link to `/go` and checks the source exists before sending the user to it. 

Each results page is allowed to grow to ten results before it is paginated. On page one, only the next page is shown. After page one, users are able to traverse to the previous page and back to the first page. The next link will disappear on the last page. 

### unavailable.html
The page is shown when the source for the link the user clicked on cannot be opened, and an extension of `base.html`.

`app.py` renders the page from `/go` when the source check fails. It displays the reason the source failed to load, along with a link back to the home page.

The layout is defined in `style.css` where `.unavailable-view` centers the container in the page and sets the width.

### _knowledge_panel.html
Our implementation of the knowledge panel that is included into `results.html`. 

The structure of the panel was adapted from the U.S. Web Design System summary box, the attribution is linked in the source. 

The panel displays a title, a summary, and a list of facts, alongside the links to the sources. We again use conditionals to display only the fields that the panel has values for.

The values are passed from `app.py` under the name **panel**. The layout is defined in `style.css`, where `.knowledge-panel` draws the border around the panel and `.knowledge-panel-facts` separates the facts into columns.

### _search_form.html
Our implementation of the search bar, that is included into `index.html` and `results.html`. 

The implementation is relatively simple in the file, with the layout being defined mostly in `style.css`. `.search-row` wraps the text and the button in a container and separates it into two columns. `.search-row input` and `.search-row button` remove the default margin from Simple.css.

The form sends the user's input to `/search` under the name **query**. It also sends the current theme in a hidden field.




