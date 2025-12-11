#syntax=docker/dockerfile:1.2
FROM node:lts
#FROM node:16.15.1-buster

ADD . /app
WORKDIR /app

RUN yarn

CMD ["yarn", "start"]
